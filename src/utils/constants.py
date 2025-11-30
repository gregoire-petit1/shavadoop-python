"""Global constants for Shavadoop MapReduce framework."""

# Network ports
DEFAULT_MASTER_PORT = 9000
DEFAULT_WORKER_CONTROL_PORT = 5000
DEFAULT_WORKER_SHUFFLE_PORT = 10000

# Timeouts (seconds)
WORKER_CONNECT_TIMEOUT = 10.0
WORKER_JOB_TIMEOUT = 3600.0  # 1 hour
SHUFFLE_SEND_TIMEOUT = 30.0
PHASE_SYNC_TIMEOUT = 600.0  # 10 minutes

# Data processing
CHUNK_SIZE_BYTES = 64 * 1024 * 1024  # 64 MiB
SHUFFLE_BATCH_SIZE = 1000  # Number of keys per shuffle message
MAX_LINE_LENGTH = 1024 * 1024  # 1 MiB max line length

# SSH deployment
SSH_MAX_RATE = 5  # Max 5 SSH connections per minute
SSH_RATE_WINDOW = 60  # Time window in seconds
SSH_TIMEOUT = 30.0  # SSH command timeout

# Paths
DEFAULT_COMMONCRAWL_BASE = "/cal/commoncrawl"
DEFAULT_PROJECT_BASE = "~/mapreduce"
DEFAULT_RESULTS_DIR = "./results"
DEFAULT_CONFIG_DIR = "./config"

# Job types
JOB_TYPE_WORDCOUNT = "wordcount"
JOB_TYPE_LANGDETECT = "langdetect"
JOB_TYPE_FREQ_SORT = "freq_sort"

# Message types (TCP protocol)
MSG_REGISTER_WORKER = "register_worker"
MSG_START_JOB = "start_job"
MSG_PHASE_DONE = "phase_done"
MSG_BEGIN_REDUCE = "begin_reduce"
MSG_SHUFFLE_DATA = "shuffle_data"
MSG_JOB_RESULT = "job_result_summary"
MSG_PING = "ping"
MSG_PONG = "pong"
MSG_ERROR = "error"

# Phases
PHASE_MAP = "map"
PHASE_SHUFFLE = "shuffle"
PHASE_REDUCE = "reduce"

# Hash functions
HASH_MD5 = "md5"
HASH_SHA1 = "sha1"
HASH_CRC32 = "crc32"
DEFAULT_HASH = HASH_MD5

# Logging
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# File patterns
WARC_WET_PATTERN = "*.warc.wet"

# Debugging
DEBUG_MODE = False
