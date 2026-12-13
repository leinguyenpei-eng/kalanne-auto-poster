# UTM checkout check — 2026-12-13

Read-only, no purchase/info entry.
- Book page keeps all UTM params, no stripping redirect.
- Buy button goes to buy.stripe.com payment link; checkout URL has NO
  query string: no utm_*, no client_reference_id. Attribution dies at
  checkout. Fix needed on website: pass utm_content into Stripe
  client_reference_id (payment links support ?client_reference_id=).
- Canonical href not verifiable from rendered view.
- Cookie notice mentions analytics/ads/checkout; tool not named on page.
