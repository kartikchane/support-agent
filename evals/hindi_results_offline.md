# Hindi and Hinglish results on 30 test questions (offline mode)

| Measure | Score |
|---|---|
| Overall correct | 93% (28/30) |
| Hinglish | 89% (17/19) |
| Hindi | 100% (11/11) |

## Failures

- **Free delivery ke liye kitne ka order chahiye?** (expected: shipping#shipping-charges)  
  Source: orders#cancelling-an-order  
  Reply: Hamari policy (English mein): An order can be cancelled for free until it ships. After it ships, refuse the parcel at the door or return it after delivery.
- **Galat product aa gaya** (expected: orders#damaged-or-wrong-items)  
  Source: warranty#claiming-warranty  
  Reply: Hamari policy (English mein): Take the product and its invoice to the brand's authorised service centre. The store does not repair products itself.
