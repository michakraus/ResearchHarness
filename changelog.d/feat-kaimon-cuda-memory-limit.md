- **On Linux, a Julia session of Kaimon allocates at most 80 GiB of CUDA device memory.**
  `kaimon.service` sets `JULIA_CUDA_HARD_MEMORY_LIMIT=80GiB`. On a machine with 121 GiB of memory
  that the GPU shares, one CUDA job used all of it three times in an evening, and each time the
  kernel's out-of-memory killer ended the desktop session. The limit does not count unified or host
  memory. It holds for each process, so two large sessions together can still fill the memory.
  `kaimon.plist` does not set it.
