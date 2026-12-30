"""
Where the wording changes: "high", "medium", "low" and the like.

For wording only. No signal, score or call reads these. A band is decided on the figure
as it is shown (rounded), so the two agree. A figure exactly on a limit takes the higher
band, except where the name says ABOVE or UP_TO.
"""

# Average gross margin (fraction)
GROSS_MARGIN_HIGH_FROM = 0.40
GROSS_MARGIN_MEDIUM_FROM = 0.20
# Yearly swing of the gross margin: its standard deviation (fraction, 0.02 = 2 points)
MARGIN_SWING_STEADY_UP_TO = 0.02
MARGIN_SWING_MODERATE_UP_TO = 0.05
# Free cash flow yearly growth
CASH_FLOW_GROWING_FROM = 0.0
# Of the four fundamental factors, how many positive ones colour the sentence
FACTORS_GOOD_FROM = 3
FACTORS_BAD_UP_TO = 1
# Yearly revenue growth
GROWTH_FAST_FROM = 0.15
GROWTH_MODERATE_FROM = 0.05
GROWTH_SLOW_FROM = 0.0
# Reports that beat the estimate
BEAT_MIN_QUARTERS = 4
BEATS_USUALLY_FROM = 0.75
BEATS_RARELY_UP_TO = 0.25
# Margin of safety: above +0.20 is below our estimate, below -0.20 is above it
MARGIN_OF_SAFETY_NEAR_UP_TO = 0.20
# Debt / equity (ratio)
DEBT_HEAVY_ABOVE = 3.0
DEBT_MODERATE_FROM = 1.0
# Current ratio
CURRENT_RATIO_HEALTHY_FROM = 1.5
CURRENT_RATIO_TIGHT_FROM = 1.0
# Beta
BETA_MORE_THAN_MARKET_ABOVE = 1.3
BETA_LIKE_MARKET_FROM = 0.8
# Technical composite (-1 to +1)
COMPOSITE_UP_FROM = 0.2
COMPOSITE_DOWN_UP_TO = -0.2
# Home page line: an analyst is named only when its part of the score reaches this
HOME_PULL_FROM = 1.0
