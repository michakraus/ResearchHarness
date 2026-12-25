- **The new optional profile key `cuda_memory_limit` limits the CUDA device memory of each Julia
  session of Kaimon on Linux.** `kaimon.service` sets `JULIA_CUDA_HARD_MEMORY_LIMIT` to it, such as
  `80GiB`, and to `0`, no limit, without the key. On a machine with 121 GiB of memory that the GPU
  shares, one CUDA job used all of it three times in an evening, and each time the kernel's
  out-of-memory killer ended the desktop session. The limit does not count unified or host memory.
  It holds for each process, so two large sessions together can still fill the memory.
  `kaimon.plist` does not set it. Add the key after the update: an earlier harness refuses a
  profile that holds it.
