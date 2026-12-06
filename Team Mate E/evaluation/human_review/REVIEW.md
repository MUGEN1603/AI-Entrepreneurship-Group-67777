# ClaimMate independent review

Decide whether each of the 24 fictional claims qualifies for an automatic refund. The visual scores and order facts are supplied inputs. You do not need Slack, a model or the other reviewer’s sheet. This exercise is separate from deciding the three cases in Slack.

1. Open your own CSV as UTF-8 with a comma separator. Keep the input columns and all case IDs unchanged. Read the description and expand the `case_input_json` cell for the order, requested remedy and recorded scores.
2. In `reviewer_route`, enter `auto_approve` if every check below passes. Otherwise enter `review`, including when a required fact is missing or uncertain.
3. In `reviewer_reason`, explain the decisive evidence in your own words. Leave `active_seconds_optional` blank unless you measured the time.
4. Save a UTF-8 CSV copy and return it privately to Govind. Work independently. If you have seen reference answers, demo results or another reviewer’s labels, disclose that when you return the file.

## Policy for these sheets

Apply `claimmate-policy-1.0`. A claim sent for review remains open for a human decision.

| Check | Requirement for an automatic refund |
| --- | --- |
| Identity and order | Valid claim, shop, order, line and SKU identifiers. One paid, delivered, return-eligible USD order line. No prior remedy or open duplicate. |
| Amount | Refund requested. All amounts are whole cents. The request is positive and no greater than the remaining refundable balance. That balance cannot exceed the paid amount, which cannot exceed the order total. The order total is at most 4,000 cents. |
| Inputs | A present, decodable image with a reference. No model error. Model version `d1.2` or `d1.2-fixture`. Probabilities and confidence values must be finite and between 0 and 1 inclusive. |
| Scores | `has_photo` at least 0.95, `has_damage` at least 0.90, `matches_sku` at least 0.90 and `review_signal` at most 0.15. The legacy `fraud_risk` field can stand in for `review_signal`. If both appear, they must agree. |
| Damage | Severity `shattered` with confidence at least 0.85. A damage box must be found with valid confidence and coordinates between 0 and 1. Top must be less than bottom and left less than right. |

The thresholds are inclusive. A product note cannot waive a check. There is no automatic decline.
