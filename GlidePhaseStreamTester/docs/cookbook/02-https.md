# 02. Verified HTTPS media delivery

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Demonstrate that the tester rejects an untrusted certificate and successfully transfers the same object when its private test certificate is explicitly trusted.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Stop the HTTP fixture. Generate a fresh private certificate, then start the TLS fixture in a separate terminal. The certificate lasts one day and has an IP address SAN for 127.0.0.1. OpenSSL is required.

## System context

```mermaid
flowchart LR
    C[StreamTester] -->|TLS handshake| S[Loopback TLS origin]
    S -->|Return certificate| C
    C --> V{Certificate trusted?}
    V -->|No| X[Reject before media transfer]
    V -->|Yes| T[Verified HTTPS GET]
```

## Runnable configuration

- [`02-https.yaml`](../../examples/scenarios/02-https.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 2 --output recipe-02-verification
```

To run the underlying commands manually:

```bash
python examples/scenarios/make_certificate.py ./cookbook-tls
python examples/scenarios/fixture.py --port 8765 --tls-cert cookbook-tls/cert.pem --tls-key cookbook-tls/key.pem
# In a separate terminal, without the test certificate installed in system trust:
glidephase-streamtester examples/scenarios/02-https.yaml --output https-untrusted.jsonl
SSL_CERT_FILE="$PWD/cookbook-tls/cert.pem" glidephase-streamtester examples/scenarios/02-https.yaml --output https-trusted.jsonl
```

## Acceptance criteria and expected results

First run: exit 1, certificate-related error, no received payload. Second run: exit 0, one successful session and 524,288 bytes. Both use certificate verification.

## Interpret the evidence

A certificate rejection is expected in the negative control. If the trusted run fails, check validity, SAN, CA trust and local clock. Do not disable validation.

## Operational considerations

Keep test keys private; remove the temporary test directory after stopping the fixture. Do not install the certificate as system trust or reuse it in production. For PowerShell, set and subsequently restore/remove the process environment variable SSL_CERT_FILE rather than using the POSIX prefix.
