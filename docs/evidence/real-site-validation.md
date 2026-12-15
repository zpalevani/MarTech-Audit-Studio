# Real website validation

## Founder's test

- **Date:** 12 December 2026.
- **Site:** zarapalevani.com, the Founder's own website.
- **Result:** V2 reported a Google Analytics 4 ID and a Google Tag Manager ID. The
  Founder confirmed independently that both match the site's actual implementation.

This record is the Founder's account. The report itself was not saved to the
repository.

What it shows: the two IDs were identified correctly on one real site.

What it does not show: that events, consent signals or duplicates were read
correctly, that other platforms would be found, or how the tool behaves on other
sites. The test was run before the robots.txt rules were added.

## Repeat run after the robots.txt rules

- **Date:** 15 December 2026, 02:10 UTC.
- **Site:** zarapalevani.com.
- **Result:** the analysis completed in about 14 seconds. It reported Google
  Analytics 4 (G-0SJX0J2TVH) as attempted and blocked, with a page_view event,
  and Google Tag Manager (GTM-TTJX54) as loaded.
- **Screenshot:** [the result screen](../screenshots/real-analysis.png).

This is one run of the same site. It does not widen what the Founder's test shows.

## Automated runs on the demonstration site

The local application analyzed web-auditor.zarapalevani.com several times on the
same date. Each run completed in about 15 seconds. It reported three tag IDs that
appear on that page as text only, with nothing running, which is what the page holds.
These runs were also made before the robots.txt rules were added.
