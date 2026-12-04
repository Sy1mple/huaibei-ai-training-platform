import engine
from pathlib import Path
if __name__=='__main__':
 result=engine.parallel_image(Path(__file__).parent/'basketball1.png',Path(__file__).parent/'validation/parallel')
 assert len(result)==2 and len(result[1]['detections'])>0
 print('Offline classification/detection parallel processes PASS')
