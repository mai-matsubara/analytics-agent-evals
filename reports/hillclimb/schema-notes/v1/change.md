# v1: standard row exclusions

Analyzer (fresh, train traces only). Behaviour: the agent does not apply the warehouse's standard row exclusions (test customers, cancelled orders, rejected returns) when computing order- and return-based metrics. 13 of 15 train answer cases fail in at least one rep and each carries a missing-filter hint (test customers 12, cancelled 1 alone, rejected returns 2). A coupled error: 4 cases subtract refunds from net revenue; the grader's expected value shows net revenue is not net of refunds, so one line fixes the base. Expected gain on train about 6 to 9 cases, above the ~3-case noise floor. Regression risk for decline/clarify cases low.

Secondary, not targeted: "last month" read as the current month in two reps.
