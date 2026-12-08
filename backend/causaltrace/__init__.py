"""CausalTrace: explainable root cause analysis for industrial incidents."""
import os

# FAISS and PyTorch each ship an OpenMP runtime. On Apple Silicon, loading both
# in one process with multi-threaded OpenMP can segfault, so pin OpenMP to one
# thread. This must run before either library is imported anywhere.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

__version__ = "1.0.0"
