import math
import unittest
import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal
from burst_detector import (BurstDetector, Prediction, ExponentialFilter, compare,
    detect_frames, aggregate_events, EventAggregator, calibrate, metrics)


def frame(values,start=0):
    return pd.DataFrame({"value":values},index=pd.RangeIndex(start,start+len(values)))


class ComparisonTests(unittest.TestCase):
    def test_specification_figure(self):
        o=compare(12.498,Prediction(3.11,2.443,5),1,threshold_multiplier=2)
        self.assertTrue(o.burst)
        self.assertAlmostEqual(o.threshold,7.996)

    def test_signed_trend_and_equality(self):
        p=Prediction(100,-5,95)
        self.assertEqual(compare(90,p,2,threshold_multiplier=2).threshold,90)
        self.assertTrue(compare(90,p,2,threshold_multiplier=2).burst)
        self.assertFalse(compare(89,p,2,threshold_multiplier=2).burst)

    def test_statistical_strict_and_zero(self):
        p=Prediction(100,0,100)
        self.assertFalse(compare(120,p,10,mode="statistical",threshold_multiplier=2).burst)
        self.assertTrue(compare(121,p,10,mode="statistical",threshold_multiplier=2).burst)
        self.assertFalse(compare(100,p,0,mode="statistical").burst)
        o=compare(101,p,0,mode="statistical")
        self.assertTrue(o.burst)
        self.assertTrue(math.isnan(o.severity))

    def test_positive_multiplier_monotonic(self):
        p=Prediction(100,5,105)
        for mode in ("augustine","statistical"):
            self.assertLess(compare(100,p,5,mode=mode,threshold_multiplier=1).threshold,
                            compare(100,p,5,mode=mode,threshold_multiplier=3).threshold)

    def test_invalid(self):
        for k in (0,-1,1.5,True,None,16):
            with self.subTest(k=k), self.assertRaises(ValueError):
                compare(1,Prediction(1,1,1),1,threshold_multiplier=k)
        with self.assertRaises(ValueError): compare(1,Prediction(1,1,1),-1)


class FilterTests(unittest.TestCase):
    def test_hand_calculated(self):
        f=ExponentialFilter(.5,.25)
        f.initialize(10)
        f.update(14)
        self.assertEqual(f.predict(),Prediction(12,.5,12.5))
        f.update(16)
        self.assertEqual(f.predict(),Prediction(14,.9375,15.1875))

    def test_custom_filter(self):
        class Constant:
            def initialize(self,first): self.first=first
            def predict(self): return Prediction(self.first,0,self.first)
            def update(self,actual): pass
        out=BurstDetector(mode="statistical",filter_factory=Constant).fit(frame([10]*4)).transform(frame([12],4))
        self.assertTrue(out.burst.iloc[0])
        self.assertEqual(out.predicted.iloc[0],10)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.hist=frame([9,10,11,10,9,10,11,10])
        self.data=frame([10,10,25,26,10,10,11],8)

    def test_batch_stream_equivalence_both_modes_and_policies(self):
        for mode in ("augustine","statistical"):
            for policy in ("continuous","exclude_bursts"):
                with self.subTest(mode=mode,policy=policy):
                    kw=dict(mode=mode, adaptation_policy=policy)
                    batch=BurstDetector(**kw).fit(self.hist).transform(self.data)
                    stream=BurstDetector(**kw).fit(self.hist)
                    parts=[stream.transform(self.data.iloc[:2]),stream.transform(self.data.iloc[2:3]),
                           stream.transform(self.data.iloc[3:])]
                    assert_frame_equal(batch,pd.concat(parts))

    def test_no_leakage_and_policy(self):
        first=frame([100],8)
        base=BurstDetector(mode="statistical").fit(self.hist)
        frozen=BurstDetector(mode="statistical",adaptation_policy="exclude_bursts").fit(self.hist)
        normal=BurstDetector(mode="statistical").fit(self.hist)
        alternate=normal.transform(frame([10],8))
        a=base.transform(first); b=frozen.transform(first)
        self.assertEqual(a.threshold.iloc[0],alternate.threshold.iloc[0])
        assert_frame_equal(a,b)
        self.assertTrue(a.burst.iloc[0])
        self.assertGreater(base.residual_stats_.n,frozen.residual_stats_.n)
        self.assertGreater(base.transform(frame([10],9)).predicted.iloc[0],
                           frozen.transform(frame([10],9)).predicted.iloc[0])

    def test_inputs_not_mutated_and_selectors(self):
        original=self.data.assign(label="test")
        copy=original.copy()
        r=BurstDetector().fit(self.hist,"value").transform(original,"value")
        assert_frame_equal(copy,original)
        self.assertEqual(list(r.label),["test"]*len(r))
        self.assertEqual(len(r),len(original))
        d=BurstDetector().fit(self.hist,1)
        with self.assertRaises(KeyError): d.transform(original,0)

    def test_invalid_input_does_not_advance(self):
        d=BurstDetector().fit(self.hist)
        for bad in (frame([1,float("nan")],8),frame([1],9),frame([1,2],7),
                    frame([1],8).assign(burst=False), frame(["bad"],8)):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                d.transform(bad)
            self.assertEqual(d.last_timestamp_,7)
        with self.assertRaises(ValueError): BurstDetector().fit(frame([]))
        with self.assertRaises(ValueError): BurstDetector().fit(frame([1,2]))
        with self.assertRaises(RuntimeError): BurstDetector().transform(self.data)

    def test_datetime_and_irregular(self):
        h=self.hist.set_axis(pd.date_range("2025-01-01",periods=8,freq="min"))
        i=self.data.set_axis(pd.date_range("2025-01-01 00:08",periods=7,freq="min"))
        d=BurstDetector().fit(h)
        self.assertEqual(len(d.transform(i)),7)
        with self.assertRaises(ValueError): BurstDetector().fit(h.drop(h.index[3]))

    def test_constant_and_permanent_step(self):
        history=frame([100]*30)
        constant=frame([100]*5,30)
        self.assertFalse(BurstDetector(mode="statistical").fit(history).transform(constant).burst.any())
        self.assertTrue(BurstDetector().fit(history).transform(constant).burst.all())
        shifted=frame([160]*80,30)
        continuous=BurstDetector(mode="statistical").fit(history).transform(shifted)
        excluded=BurstDetector(mode="statistical",adaptation_policy="exclude_bursts").fit(history).transform(shifted)
        self.assertTrue(continuous.burst.iloc[0])
        self.assertFalse(continuous.burst.iloc[-1])
        self.assertTrue(excluded.burst.all())

    def test_declining_and_periodic_signals(self):
        h=frame(np.arange(100,70,-1))
        i=frame(np.arange(70,60,-1),30)
        result=BurstDetector().fit(h).transform(i)
        self.assertTrue((result.trend<0).all())
        wave=100+2*np.sin(np.arange(120)*2*np.pi/20)
        d=BurstDetector(mode="statistical").fit(frame(wave[:80]))
        out=d.transform(frame(wave[80:],80))
        self.assertTrue(np.isfinite(out.threshold).all())
        self.assertEqual(len(out),40)

    def test_independent_signals(self):
        a=BurstDetector(mode="statistical").fit(frame([10]*5))
        b=BurstDetector(mode="statistical").fit(frame([1000]*5))
        a.transform(frame([100],5))
        self.assertEqual(b.last_timestamp_,4)
        self.assertFalse(b.transform(frame([1000],5)).burst.iloc[0])

    def test_refit(self):
        d=BurstDetector().fit(self.hist); a=d.transform(self.data)
        d.fit(self.hist); b=d.transform(self.data)
        assert_frame_equal(a,b)

    def test_state_moments(self):
        d=BurstDetector(mode="statistical").fit(self.hist)
        f=ExponentialFilter()
        f.initialize(9)
        errors=[]
        for v in self.hist.value.iloc[1:]:
            errors.append(v-f.predict().forecast)
            f.update(v)
        self.assertAlmostEqual(d.residual_stats_.std,np.std(errors,ddof=1))

    def test_three_ports(self):
        a=frame([5,12],5);s=frame([3,3],5);b=frame([2,2],5)
        r=detect_frames(a,s,b,residual_std=1,threshold_multiplier=2)
        self.assertEqual(list(r.burst),[False,True])
        with self.assertRaises(ValueError):
            detect_frames(a,s,frame([1,2],6),residual_std=1)
        r=detect_frames(a,s,b.assign(forecast=[4,5]),forecast_column="forecast",
                        mode="statistical",residual_std=1,threshold_multiplier=2)
        self.assertEqual(list(r.predicted),[4,5])


class EventTests(unittest.TestCase):
    def setUp(self):
        self.rows=frame([1,9,12,1,11,7,1,1,8],0).assign(
            burst=[False,True,True,False,True,True,False,False,True],
            severity=[0,1,2,0,5,2,0,0,4],mode="statistical")

    def test_strict(self):
        e=aggregate_events(self.rows,"value")
        self.assertEqual(list(e.start),[1,4,8])
        self.assertEqual(list(e.end),[2,5,8])

    def test_gap_and_streaming(self):
        e=aggregate_events(self.rows,"value",max_gap=1,signal_id="queries")
        self.assertEqual(list(e.start),[1,8])
        self.assertEqual(list(e.end),[5,8])
        self.assertEqual(e.iloc[0].sample_count,4)
        self.assertEqual(e.iloc[0].gap_count,1)
        self.assertEqual(e.iloc[0].peak_time,2)
        self.assertEqual(e.iloc[0].peak_severity,5)
        self.assertEqual(e.iloc[0].mean_value,9.75)
        g=EventAggregator(1,"queries")
        parts=[g.consume(self.rows.iloc[:3]),g.consume(self.rows.iloc[3:4]),
               g.consume(self.rows.iloc[4:]),g.flush()]
        assert_frame_equal(e,pd.concat([p for p in parts if not p.empty],ignore_index=True))

    def test_no_event(self):
        self.assertTrue(aggregate_events(self.rows.assign(burst=False)).empty)

    def test_pending_gap_not_included(self):
        g=EventAggregator(3)
        g.consume(self.rows.iloc[:4])
        e=g.flush()
        self.assertEqual(e.end.iloc[0],2)
        self.assertEqual(e.gap_count.iloc[0],0)
        self.assertTrue(g.flush().empty)


class CalibrationTests(unittest.TestCase):
    def test_grid_and_scores(self):
        h=frame([10,11,9,10]*5)
        c=frame([10,11,30,30,10,9],20)
        labels=pd.Series([0,0,1,1,0,0],index=c.index)
        kw=dict(mode="statistical",alphas=(.1,.2),betas=(.1,),multipliers=(2,3),
                adaptation_policies=("continuous","exclude_bursts"))
        best,trials=calibrate(h,c,labels=labels,**kw)
        self.assertEqual(len(trials),8)
        self.assertEqual(trials.f05.iloc[0],trials.f05.max())
        result=BurstDetector(**best).fit(h).transform(c)
        self.assertAlmostEqual(metrics(labels,result.burst)["f05"],trials.f05.iloc[0])
        best,trials=calibrate(h,frame([10,9,11,10],20),**kw)
        self.assertTrue(trials.target_met.iloc[0] or not trials.target_met.any())

    def test_metrics(self):
        m=metrics([1,1,0,0],[1,0,1,0])
        self.assertEqual((m["tp"],m["fp"],m["fn"],m["tn"]),(1,1,1,1))
        self.assertAlmostEqual(m["f05"],.5)
        with self.assertRaises(ValueError): metrics([1,2],[1,0])


if __name__=="__main__":
    unittest.main()
