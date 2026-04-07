"""
config/cooldown_config.py
--------------------------
Central file for ALL cooldown values and thresholds.
Change values here to tune behaviour per deployment without
touching any pipeline or model code.

All time values are in SECONDS unless noted otherwise.
"""

# ---------------------------------------------------------------------------
# Identity matching thresholds
# ---------------------------------------------------------------------------

# Minimum cosine similarity to count as a confirmed identity match
# ArcFace/InsightFace: 0.65 is safe; raise to 0.68 for stricter matching
FACE_MATCH_THRESHOLD: float = 0.65

# Score below this → attendance record flagged LOW_CONFIDENCE for review
LOW_CONFIDENCE_THRESHOLD: float = 0.60

# Number of consecutive frame matches before an ENTRY event fires
# Prevents a single false-positive frame from creating an attendance record
ENTRY_CONFIRMATION_FRAMES: int = 3

# ---------------------------------------------------------------------------
# Track identity cache
# ---------------------------------------------------------------------------

# Rolling buffer size per track (number of embeddings kept)
TRACK_EMBEDDING_BUFFER_SIZE: int = 8

# How often (in frames) a new embedding is sampled from an active track
TRACK_EMBEDDING_SAMPLE_EVERY_N_FRAMES: int = 5

# Weight decay factor: most recent embedding is weighted 1.0,
# each older one is multiplied by this factor
# e.g. 0.85 means 2nd newest = 0.85, 3rd = 0.72, ...
TRACK_EMBEDDING_WEIGHT_DECAY: float = 0.85

# ---------------------------------------------------------------------------
# Entry / exit cooldowns
# ---------------------------------------------------------------------------

# After an ENTRY fires for a person on a gateway, ignore further ENTRY
# events for the same person+gateway for this many seconds
ENTRY_COOLDOWN_SECONDS: int = 600          # 10 minutes

# Same for EXIT events
EXIT_COOLDOWN_SECONDS: int = 600           # 10 minutes

# ---------------------------------------------------------------------------
# Pending crossing buffer
# ---------------------------------------------------------------------------

# If a track is lost while inside the gateway zone, hold a "pending crossing"
# for this many seconds waiting for a matching track on the other side
PENDING_CROSSING_HOLD_SECONDS: int = 5

# Width (pixels) of the gateway approach zone on each side of the line
# A track within this distance is considered "approaching" the gateway
GATEWAY_APPROACH_ZONE_PX: int = 60

# ---------------------------------------------------------------------------
# Full-frame direction (default when no explicit gateway line is defined)
# ---------------------------------------------------------------------------

# Fraction of frame width/height from each edge that counts as the
# "crossing zone" for full-frame directional detection
FULLFRAME_EDGE_ZONE_FRACTION: float = 0.15

# Minimum pixel displacement of centroid over last N frames to count
# as intentional movement (filters jitter)
DIRECTION_MIN_DISPLACEMENT_PX: int = 20

# Number of past centroids used to compute direction vector
DIRECTION_HISTORY_FRAMES: int = 5

# ---------------------------------------------------------------------------
# Session / attendance rules
# ---------------------------------------------------------------------------

# Minimum dwell time (seconds) inside premises to count as attendance
# Shorter than this → flagged as HOVER, not pushed to HRMS
HOVER_MINIMUM_DWELL_SECONDS: int = 120     # 2 minutes

# If a person re-appears on the SAME gateway within this window after an
# EXIT, treat it as a re-entry (resume session) rather than a new attendance
REENTRY_WINDOW_SECONDS: int = 180          # 3 minutes

# How long a person must be absent from ALL cameras before firing EXIT
# (prevents false exits during brief occlusions or camera switches)
ABSENT_EXIT_THRESHOLD_SECONDS: int = 300   # 5 minutes

# ---------------------------------------------------------------------------
# Midnight / low-confidence rules
# ---------------------------------------------------------------------------

# Hour (24h) after which a person still inside is flagged for review
MIDNIGHT_FLAG_HOUR: int = 23               # 11 PM

# Hour (24h) before which an exit after midnight is flagged LOW_CONFIDENCE
MIDNIGHT_CLEAR_HOUR: int = 6              # 6 AM

# ---------------------------------------------------------------------------
# Embedding cache end-of-day flush
# ---------------------------------------------------------------------------

# Hour (24h) at which daily track embedding caches are flushed
# Set to just after midnight so overnight staff are still tracked
DAILY_CACHE_FLUSH_HOUR: int = 0           # midnight

# ---------------------------------------------------------------------------
# Resource manager thresholds
# ---------------------------------------------------------------------------

# RAM % above which stream count is reduced
RAM_HIGH_THRESHOLD_PCT: float = 80.0

# RAM % above which system drops to LOW performance mode
RAM_CRITICAL_THRESHOLD_PCT: float = 90.0

# CPU % above which FPS is reduced
CPU_HIGH_THRESHOLD_PCT: float = 85.0

# Available RAM (GB) thresholds for max concurrent streams
RAM_STREAMS_MAP: dict = {
    # available_gb : max_streams
    4.0: 4,
    2.0: 2,
    1.0: 1,
}

# ---------------------------------------------------------------------------
# Missing engine
# ---------------------------------------------------------------------------

# If the gap between last SYSTEM_SHUTDOWN and current boot exceeds this,
# flag it as a missing window requiring admin review
MISSING_WINDOW_FLAG_SECONDS: int = 28800  # 8 hours

# How many consecutive FRAME_FAIL events classify as an input error
INPUT_ERROR_CONSECUTIVE_THRESHOLD: int = 10

# How many consecutive processing errors classify as a processing error
PROCESSING_ERROR_CONSECUTIVE_THRESHOLD: int = 5

# ---------------------------------------------------------------------------
# HRMS client
# ---------------------------------------------------------------------------

HRMS_RETRY_ATTEMPTS: int = 3
HRMS_RETRY_DELAY_SECONDS: float = 2.0