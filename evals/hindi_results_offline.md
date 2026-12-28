# Hindi and Hinglish results on 30 test questions (offline mode)

| Measure | Score |
|---|---|
| Overall correct | 93% (28/30) |
| Hinglish | 89% (17/19) |
| Hindi | 100% (11/11) |

## Failures

- **Free delivery ke liye kitne ka order chahiye?** (expected: shipping#shipping-charges)  
  Got: orders#cancelling-an-order
- **Galat product aa gaya** (expected: orders#damaged-or-wrong-items)  
  Got: warranty#claiming-warranty
