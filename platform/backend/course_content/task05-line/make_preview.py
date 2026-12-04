from line_runtime import *
c=LineConfig(duration=30)
write_scene(simulate(c,make_products(c,6),ManualDebugModel({'P000':'red','P001':'green','P002':'blue'})),Path(__file__).parent/'preview')
