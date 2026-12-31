# Licence evidence log

Quotes captured from official pages on 2026-12-11. This log records what was read, not legal advice. A source is approved only when an explicit permission statement supports training and redistribution for the intended use.

## Approved

### UCDP
- Source: https://ucdp.uu.se/downloads/
- Statement: "All datasets are free of charge and licensed under CC BY 4.0 — you are free to use and redistribute them provided you cite the relevant publications listed with each dataset."
- Decision: approved for training and redistribution with citation. Recorded per resource in `licenses.csv`.

### GDELT
- Source: https://www.gdeltproject.org/about.html
- Statement: "You may redistribute, rehost, republish, and mirror any of the GDELT datasets in any form. However, any use or redistribution of the data must include a citation."
- Decision: approved for the GDELT datasets themselves, with citation. Does **not** extend to linked third-party article text, which remains excluded.

## Per-resource, not blanket

### HDX
- Source: https://data.humdata.org/api/3/action/package_search
- Mechanism: each dataset carries machine-readable `license_id` and `license_title`. Observed values include `cc-by`, `cc-by-sa`, `cc-by-igo` and `hdx-other`.
- Decision: approval is per dataset, read from the API at collection time. `cc-by-sa` forces share-alike on any derived corpus. `hdx-other` needs manual reading. No blanket approval.

### COW (Correlates of War)
- Source: https://correlatesofwar.org/faq/ (question "What are the use restrictions of the COW data?")
- Statement: "We encourage the use of COW data under certain guidelines. 1) The data be properly cited. 2) COW data users cannot charge for access."
- Homepage confirms intent: "We are committed to the free public release of data sets to the research community".
- Decision: **approved** for training and research redistribution with attribution, under the condition that COW data is never sold or placed behind paid access. That condition is written into every COW record's attribution text.
- Correction to an earlier entry: this was previously recorded as "no licence wording could be retrieved". That was wrong. The site was unreachable from the development laptop (TCP timeout, curl exit 28); it responds normally from the collection server (HTTP 200) and through a text reader.

## Unverified, stays pending

### data.gov.in
- Finding: the bare host redirects (301) from `data.gov.in` to `www.data.gov.in`, which returns 200. The Government Open Data Licence page could not be retrieved through the reader, and `api.data.gov.in/resource` without a registered key returned 404.
- Decision: pending. Needs a registered API key and a read of the GODL text on `www.data.gov.in`.

### ReliefWeb
- Sources read: https://apidoc.reliefweb.int/ and a live call.
- Evidence: `api.reliefweb.int/v1/reports` returns **410 Gone** (v1 retired). `v2` exists but returns **403** with body: "You are not using an approved appname. Kindly request an appname from ReliefWeb here: https://apidoc.reliefweb.int/#appname".
- Documentation states: "Every API URL needs a pre-approved appname ... Request one with this short form ... ReliefWeb reviews requests and replies by email." Terms add: "Materials may be owned by their original sources, so respect their rights."
- Decision: **pending**, and now blocked on an external approval, not on an unknown URL. Needs an approved appname obtained by submitting ReliefWeb's form and receiving email approval.

### UNHCR
- Direct route: `www.unhcr.org` returns **403** to this host for every page tried (terms-use, refugee-statistics, data-use, methodology), and `api.unhcr.org/docs/1.0/` returns **404**. No licence statement retrievable directly, so `api-unhcr-org-direct` stays pending.
- Licensed route: UNHCR publishes its population data on HDX, where each dataset carries an explicit `license_id`. The four collected UNHCR datasets are **CC BY-IGO**, which permits reuse with attribution.
- Decision: **approved through the HDX channel**. 29,937 UNHCR records are in the corpus under `hdx`, covering India, Bangladesh, Myanmar and Nepal.

### UN Digital Library — rejected
- Source: https://www.un.org/en/about-us/terms-of-use (the Digital Library points to the UN terms).
- Statement: "The United Nations grants permission to Users to visit the Site and to download and copy the information, documents and materials ... for the User's personal, non-commercial use, **without any right to resell or redistribute them or to compile or create derivative works therefrom**."
- Finding: the Digital Library does expose machine-readable access — `oai2d?verb=Identify` answers 200 and a MARCXML export (`search?...&of=xm`) returns real records — but the terms forbid redistribution, compilation and derivative works. Training a model and releasing the corpus falls inside all three.
- Decision: **excluded**. The access method is fine; the licence is not.

### CIA Reading Room — cannot be harvested
- Sources read: https://www.cia.gov/robots.txt and live calls.
- robots.txt for `User-agent: *` lists `Disallow: /readingroom/search/`, `Disallow: /readingroom/advanced-search-view/`, `Disallow: /readingroom/request/` and `Crawl-delay: 10`.
- Live attempts: every collection, search and sitemap URL returns the same ~42 KB HTML shell with no document listing; a real browser session rendered only the site banner and zero document links. The advertised `sitemap/sitemap-0.xml` also returns that HTML shell instead of XML.
- Decision: **excluded**. The documents are US federal works and public domain, but the only route to them is a search endpoint the site explicitly disallows, and no machine-readable index is offered.

### GovInfo — blocked on a credential
- Evidence: `https://api.govinfo.gov/collections?api_key=` returns **401**.
- Finding: the rights position is workable (US federal works are public domain, subject to third-party material), but every call requires an `api_key` issued free by self-service at api.data.gov.
- Decision: **pending**. Nothing about rights blocks it; the key does.

### ACLED, SIPRI, ICRC, PRS, LIAR
- Decision: pending as recorded in `licenses.csv`. Written permission needed; none obtained.
