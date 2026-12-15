from __future__ import annotations

from pathlib import Path
from typing import ClassVar, Sequence
import numpy as np
import plotly.graph_objects as go
import subprocess
import socket
import time 
from pydantic import BaseModel, PrivateAttr
import os 
import signal
import threading
from .config.xrfconfig import XRFConfigure
from .config.write_json import write_json
from .detector_noise.xray_tube import get_flu
from .detector_noise.pipeline import apply_detectornoise
from plotly.subplots import make_subplots
from tqdm import tqdm
import re 
import sys
import json
from typing import Dict
from urllib.parse import urlencode
from copy import deepcopy
from pathlib import Path
import json
class RoboAiXrfSimulation(BaseModel):

    config: XRFConfigure
    config_path: Path
