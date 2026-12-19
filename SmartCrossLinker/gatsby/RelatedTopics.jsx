import React from "react";
import { Link } from "gatsby";

export default function RelatedTopics({ links = [] }) {
  if (!links.length) return null;
  return (
    <nav aria-label="Related topics">
      <h2>Related topics</h2>
      <ul>
        {links.map(({ url, title }) => (
          <li key={url}><Link to={url}>{title}</Link></li>
        ))}
      </ul>
    </nav>
  );
}
