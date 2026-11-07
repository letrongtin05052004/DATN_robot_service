"""Run with Pi vision venv; audit its dependencies, keeping APT metadata separate."""
import importlib
from importlib import metadata
import itertools
from pathlib import Path
import site
import subprocess
import sys
import sysconfig

from packaging.requirements import Requirement

errors = []
assert not site.ENABLE_USER_SITE, 'Vision environment must exclude user-site'
assert not any(path.endswith('/dist-packages') for path in sys.path), sys.path
assert importlib.util.find_spec('triton') is None, 'GPU-only Triton leaked into CPU runtime'
packages = list(metadata.distributions(path=[sysconfig.get_path('purelib')]))
for package in packages:
    for raw in package.requires or []:
        requirement = Requirement(raw)
        if requirement.marker and not requirement.marker.evaluate({'extra': ''}):
            continue
        try:
            version = metadata.version(requirement.name)
        except metadata.PackageNotFoundError:
            errors.append(f'{package.name}: missing {requirement}')
            continue
        if requirement.specifier and version not in requirement.specifier:
            errors.append(f'{package.name}: {requirement}, installed {version}')
assert not errors, '\n'.join(errors)
subprocess.run([sys.executable, '-I', '-m', 'pip', 'check'], check=True)
for order in itertools.permutations(('cv2', 'tensorflow', 'torchvision')):
    subprocess.run([sys.executable, '-I', '-X', 'faulthandler', '-c',
                    '; '.join(f'import {name}' for name in order)],
                   check=True, timeout=120)
    print('Import order PASS:', order, flush=True)
for name in ('torch', 'torchvision', 'cv2', 'mediapipe', 'tensorflow', 'picamera2', 'paho.mqtt.client'):
    print('Import:', name, flush=True)
    importlib.import_module(name)
import torch
assert torch.version.cuda is None, f'Expected CPU torch, got CUDA {torch.version.cuda}'
import cv2
cascade = Path(cv2.__file__).parent / 'data/haarcascade_frontalface_default.xml'
assert not cv2.CascadeClassifier(str(cascade)).empty(), str(cascade)
print(f'PASS: {len(packages)} venv packages, runtime imports, CPU torch, Haar cascade')
