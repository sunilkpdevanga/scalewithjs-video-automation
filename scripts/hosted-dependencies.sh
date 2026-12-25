#!/usr/bin/env bash
# Use only standard GitHub-hosted CPU resources. No paid generation API.
set -euo pipefail
export PIP_NO_CACHE_DIR=1
sudo apt-get -o Acquire::Retries=2 update -qq
sudo apt-get install -y --no-install-recommends \
  blender ffmpeg libgl1-mesa-dri libegl1 libgl1 espeak-ng fonts-dejavu-core \
  libsndfile1 libxrender1 libxext6 libsm6 libxkbcommon0 g++
python -m pip install --retries 5 torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install --retries 5 kokoro==0.9.4 pillow 'transformers<5' 'numpy<2' 'spacy>=3.8,<3.9'
python -m pip install --retries 5 --timeout 60 https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
python -c 'import torch, kokoro, transformers, spacy; assert not torch.cuda.is_available(); spacy.load("en_core_web_sm")'
blender --version
ffmpeg -version
