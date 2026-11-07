"""Authored, dependency-free stylized pedestrian, metres, +X facing.

All visuals remain inside the conservative R=.25 collision cylinder. Gait is
rendered by the Gazebo motion plugin; LiDAR sees the actual legs and clothes.
"""

def human_links():
    skin='.69 .46 .32 1';shirt='.04 .28 .68 1';pants='.08 .11 .17 1';shoe='.025 .025 .03 1'
    def visual(name,shape,size,pose,color):
        if shape=='box':g=f'<box><size>{size}</size></box>'
        elif shape=='sphere':g=f'<sphere><radius>{size}</radius></sphere>'
        else:
            r,h=size;g=f'<cylinder><radius>{r}</radius><length>{h}</length></cylinder>'
        return f'<visual name="human_{name}"><pose>{pose}</pose><geometry>{g}</geometry><material><ambient>{color}</ambient><diffuse>{color}</diffuse><specular>.05 .05 .05 1</specular></material></visual>'
    body=visual('torso','box','.25 .34 .48','0 0 1.12 0 0 0',shirt)
    body+=visual('hips','box','.22 .31 .15','0 0 .835 0 0 0',pants)
    body+=visual('neck','cylinder',(.055,.08),'0 0 1.40 0 0 0',skin)
    body+=visual('head','sphere',.13,'0 0 1.57 0 0 0',skin)
    body+=visual('hair','sphere',.125,'-.012 0 1.61 0 0 0','.06 .035 .025 1')
    body+=visual('nose','sphere',.027,'.127 0 1.56 0 0 0',skin)
    for side in [-1,1]:body+=visual('eye_'+str(side),'sphere',.012,f'.117 {side*.045} 1.60 0 0 0','.02 .02 .02 1')
    links=''
    for label,y in [('left',.085),('right',-.085)]:
        leg=visual(label+'_leg','cylinder',(.067,.70),'0 0 -.36 0 0 0',pants)
        leg+=visual(label+'_shoe','box','.12 .13 .07','.02 0 -.745 0 0 0',shoe)
        links+=f'<link name="{label}_leg"><pose>0 {y} .80 0 0 0</pose>{leg}</link>'
    for label,y in [('left',.193),('right',-.193)]:
        arm=visual(label+'_sleeve','cylinder',(.045,.28),'0 0 -.14 0 0 0',shirt)
        arm+=visual(label+'_forearm','cylinder',(.038,.25),'0 0 -.39 0 0 0',skin)
        arm+=visual(label+'_hand','sphere',.043,'0 0 -.535 0 0 0',skin)
        links+=f'<link name="{label}_arm"><pose>0 {y} 1.32 0 0 0</pose>{arm}</link>'
    return body,links
