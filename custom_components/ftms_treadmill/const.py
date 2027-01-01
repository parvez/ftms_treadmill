"""Constants for the FTMS Treadmill integration."""

DOMAIN = "ftms_treadmill"

# A treadmill may send nothing while the belt is stopped, so silence is not a
# lost connection. After this long without data the speed is shown as 0.
QUIET_SECONDS = 10.0
RECONNECT_SECONDS = 10.0
