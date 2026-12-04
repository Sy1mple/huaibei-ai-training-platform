# Third-party components

This distribution combines project code with third-party SDKs, models, datasets and runtimes. No blanket repository license replaces their original terms. The original notices remain inside the runtime archive and SDK packages.

- Camera SDK: the bundled Orbbec SDK `experiment/LICENSE.txt` distinguishes the repository's MIT source license from its separate binary-library terms, including restrictions on modification. The user explicitly confirmed authorization to publicly redistribute the modified binaries for this release. That confirmation does not grant downstream recipients unrestricted rights; recipients must follow the applicable vendor authorization and license.
- Microphone: the release includes pinned M2 SDK reference archives and ARM64 libraries. Their provenance and checksums are preserved in `resources/microphone-sdk/manifest.json`. The platform's audio capture/serial adapter and Whisper CUDA path are separate from those reference samples.
- Whisper.cpp: MIT; original LICENSE is included with its sources and runtime snapshot.
- Models: original per-model LICENSE files are retained in `backend/models/`.
- Python packages, Paddle GPU, JavaScript libraries and other included components retain their original licenses in the runtime snapshot.
- NVIDIA drivers, the Jetson operating-system image and CUDA/TensorRT system packages are not uploaded as an operating-system image. The deployment requires a matching preinstalled baseline and records exact package versions.

Credentials, private keys, access tokens and saved student sessions are excluded from the publication. Notebook outputs in Git are cleared; release assets are pinned by SHA-256.
