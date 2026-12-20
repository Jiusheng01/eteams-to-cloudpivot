#!/usr/bin/env python3
import argparse,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.executors.live_snapshot import capture_snapshot,save_snapshot
ap=argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--app",default="cplab_exp_01"); ap.add_argument("--no-workflows",action="store_true"); a=ap.parse_args()
ls=capture_snapshot(CdpTransport(),a.app,include_workflows=not a.no_workflows); save_snapshot(ls, a.out); print(ls.state()["models"]); print(ls.state()["forms"]); print(ls.state()["workflows"]); print(len(ls.resource_keys()),"resourceKeys")