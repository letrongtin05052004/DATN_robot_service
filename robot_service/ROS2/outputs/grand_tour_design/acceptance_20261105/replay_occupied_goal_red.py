import sys,types
from pathlib import Path
import pytest
r=Path('/home/tinle/DATN/robot_service/ROS2');sys.path.insert(0,str(r/'scripts'))
p=r/'outputs/grand_tour_design/acceptance_20261105/review_3/source/scripts/grand_tour_scenario.py'
m=types.ModuleType('grand_tour_scenario');m.__file__=str(p);exec(compile(p.read_text(),str(p),'exec'),m.__dict__);sys.modules['grand_tour_scenario']=m
raise SystemExit(pytest.main(['-q',str(r/'tests/test_grand_tour_scenario.py')+'::TestGrandTourScenario::test_checkpoint_cannot_be_inside_initial_actor']))
