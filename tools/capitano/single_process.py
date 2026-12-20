"""Avoid Windows worker startup stalls when reading the small local dataset."""
from pathlib import Path
import sys
import runpy
import torch.utils.data as data
sys.path.insert(0,str(Path('GPT_SoVITS').resolve()))
Loader=data.DataLoader
class LocalLoader(Loader):
    def __init__(self,*args,**kw):
        kw.update(num_workers=0,persistent_workers=False,prefetch_factor=None)
        super().__init__(*args,**kw)
data.DataLoader=LocalLoader
runpy.run_path('GPT_SoVITS/s2_train.py',run_name='__main__')
