import torch


if not torch.cuda.is_available():
    raise SystemExit("CUDA is unavailable; refusing to start Fish Audio on CPU.")

device = torch.cuda.get_device_properties(0)
print(f"Fish Audio CUDA device: {device.name}, {device.total_memory // (1024 * 1024)} MiB")
