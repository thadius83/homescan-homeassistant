"""Constants for HomeScan."""

DOMAIN = "homescan"
RELOADING_PLAN = "homescan_reloading_plan"

CONF_USER_ID = "user_id"

# The plan layout the app sends. Goes up when an older integration couldn't read a newer plan.
PLAN_FORMAT = 1
# A big house is a few kilobytes.
MAX_PLAN_BYTES = 256 * 1024
