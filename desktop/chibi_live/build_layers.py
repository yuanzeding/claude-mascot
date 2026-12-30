#!/usr/bin/env python3
"""Cut the sticker chibi_stare.png into the layers of the live chibi (drawn by ../web/rig.js).

    python3 build_layers.py chibi_stare.png [output folder]     (numpy, scipy, scikit-image, Pillow; ~15 s)

The sticker is the full-size one (1312 x 1199) of github.com/opsCar/claude-daxiaojie-assets, chibi/.
Steps: drop the white border; split hair, dress, flower and ribbon along rough hand-drawn outlines
that a watershed snaps to the dark lines; lift out the eyes; split face, front hair and back hair;
paint what each layer hides of the one behind; save the layers at 3/4 size with rig.json (their
places and the lines of the eyelids, in sticker pixels). The built layers are in this folder, so
the app does not need this script. Art license: ATTRIBUTION.txt.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ni
from skimage.segmentation import watershed

if len(sys.argv) < 2:
    sys.exit(__doc__)
OUT=sys.argv[2] if len(sys.argv)>2 else os.path.dirname(os.path.abspath(__file__))
a=np.array(Image.open(sys.argv[1]).convert('RGBA')).astype(float)
if a.shape!=(1199,1312,4):
    sys.exit('need the full-size sticker, 1312 x 1199')
H,W=a.shape[:2]; rgb=a[...,:3]; al=a[...,3]
yy,xx=np.mgrid[:H,:W]
def poly(p):
    m=Image.new('1',(W,H)); ImageDraw.Draw(m).polygon([tuple(q) for q in p],fill=1); return np.array(m)
BODY=[(616,560),(640,556),(690,554),(708,560),(703,577),(718,583),(740,586),(750,590),(757,600),(757,625),(765,640),(780,655),(790,662),(796,676),(790,690),(772,701),(778,715),(780,723),(765,730),(764,760),(800,780),(850,815),(890,842),(906,858),(900,872),(930,888),(954,900),(952,912),(942,935),(960,950),(950,965),(940,978),(920,995),(900,1000),(880,1012),(855,1020),(830,1035),(780,1050),(740,1054),(748,1072),(765,1110),(750,1172),(645,1185),(560,1172),(545,1100),(552,1060),(568,1052),(540,1048),(510,1042),(480,1035),(455,1022),(442,1012),(420,1013),(395,998),(388,985),(370,977),(355,945),(362,938),(375,932),(362,905),(360,898),(385,885),(383,880),(410,855),(425,845),(480,802),(540,770),(558,757),(562,730),(545,715),(555,703),(535,680),(545,655),(560,640),(570,625),(571,590),(577,583),(600,585),(618,582),(625,575)]
FLOWER=[(850,108),(868,125),(878,140),(893,117),(903,125),(903,148),(928,142),(933,150),(932,172),(960,175),(960,190),(948,208),(980,207),(978,222),(950,235),(973,250),(965,262),(955,262),(966,272),(948,285),(950,298),(930,295),(922,315),(905,318),(893,318),(885,330),(875,312),(858,322),(855,300),(828,298),(820,285),(800,270),(802,255),(815,245),(782,225),(780,215),(805,208),(782,182),(780,175),(805,172),(800,160),(802,155),(820,155),(812,135),(812,128),(838,138),(848,130),(845,110)]
RIBBON=[(955,262),(1000,270),(1030,285),(1030,300),(1010,330),(1050,355),(1057,375),(1040,405),(1030,415),(1060,440),(1085,470),(1075,485),(1050,510),(1058,530),(1048,545),(1062,570),(1080,575),(1106,600),(1104,618),(1085,640),(1070,645),(1052,640),(1042,656),(1025,640),(1026,622),(1010,618),(990,618),(985,600),(965,590),(958,600),(958,608),(947,622),(935,605),(942,590),(942,575),(925,568),(885,555),(886,530),(893,450),(900,425),(898,330),(905,310),(930,300),(950,298)]
STR=[[(850,325),(885,362),(915,373),(947,373),(947,383),(920,393),(895,390),(865,378)],[(865,380),(890,403),(927,414),(924,422),(895,422),(865,410)]]
FACE=[(484,350),(500,290),(520,270),(560,300),(680,250),(700,250),(810,330),(812,400),(800,450),(795,497),(785,512),(750,537),(700,554),(660,560),(610,558),(560,550),(520,532),(503,508),(478,470),(472,400)]
lum=rgb@[.3,.59,.11]; r,g,b=[rgb[...,i] for i in range(3)]
# the white border (label of the corner) and the white gaps between curls (one point in each)
wl,_=ni.label(((rgb.min(-1)>=236)&(rgb.max(-1)-rgb.min(-1)<=12))|(al<128))
GAPS=[(346, 237), (1113, 634), (1113, 763), (1145, 914), (314, 519), (325, 612), (264, 933), (327, 365), (293, 729), (1162, 670), (271, 649), (337, 941), (308, 409), (332, 475), (224, 835), (982, 737), (271, 793), (342, 442), (648, 1090), (957, 871)]
gaps=[wl[0,0]]+[wl[y,x] for x,y in GAPS]
bg=np.isin(wl,gaps)
# small leftover white bits touching hair, outside body/face/ribbon/flower
rest=(rgb.min(-1)>=236)&~bg&~ni.binary_dilation(poly(BODY)|poly(FACE)|poly(RIBBON)|poly(FLOWER),iterations=6)
EAR=np.zeros_like(rest); EAR[380:580,470:515]=1; EAR[380:560,840:895]=1
bg|=rest&~EAR
bg=ni.binary_dilation(bg,iterations=1)|(al<250)
fg=~bg
# markers
NB=6
P={2:poly(BODY),3:poly(FLOWER),4:poly(RIBBON)}
P[4]&=~P[3]
allp=P[2]|P[3]|P[4]
mk=np.zeros((H,W),int)
for k,m in P.items(): mk[ni.binary_erosion(m,iterations=NB if k!=3 else 4)&fg]=k
mk[~ni.binary_dilation(allp,iterations=NB)&fg]=1
elev=255-lum
lab=watershed(elev,mk,mask=fg,connectivity=2)
# outline ownership: near-black (not red) -> body/ribbon/flower; red-dark -> hair
near=ni.binary_dilation(lab>1,iterations=5)&(lab==1)
black=(lum<62)&(r-g<45)
idx=ni.distance_transform_edt(lab<=1,return_distances=False,return_indices=True)
own=lab[idx[0],idx[1]]
sel=near&black; lab[sel]=own[sel]
hairish=(r-b>95)&(r-g>45)&(lum<150)            # saturated dark red/orange
edge2=ni.binary_dilation(lab==1,iterations=5)&(lab==2)&hairish&(yy<800)
lab[edge2&~((np.hypot(xx-658,yy-597)<48))]=1
for s in STR:
    m=poly(s)&(r-b>60)&(r-g>30)&(lab!=3); lab[m]=1
# the outline of the skirt's hem belongs to the dress
lab[(lab==1)&(yy>1000)&(xx>450)&(xx<862)&ni.binary_dilation(lab==2,iterations=8)]=2
# face
skin=(r>225)&(g>175)&(b>150)&(r-b<100)
edt=lambda m: ni.distance_transform_edt(m,return_distances=False,return_indices=True)
dark=lum<110
# ---- eyes
LASH_L=[(452,421),(470,422),(478,418),(481,411),(474,398),(492,401),(505,397),(511,392),(508,383),(517,387),(526,395),(545,393),(548,390),(561,396),(581,404),(593,417),(600,431),(592,433),(583,422),(565,417),(545,413),(530,416),(512,422),(500,433),(495,447),(497,460),(507,476),(502,479),(488,466),(478,453),(456,449),(453,445),(468,437),(476,430),(466,429)]
LASH_R=[(687,418),(689,408),(696,395),(704,385),(702,376),(715,377),(727,369),(731,365),(733,372),(745,368),(754,361),(760,351),(763,354),(759,365),(775,369),(785,363),(798,356),(794,366),(786,371),(808,375),(807,379),(831,378),(823,385),(831,394),(819,399),(811,411),(804,426),(801,441),(791,456),(786,452),(798,430),(800,412),(792,400),(780,392),(765,387),(735,388),(718,394),(710,404),(704,421)]
EYES=[dict(ir=(556.5,447,38,39.5),x=[490,495,500,512,530,550,575,588,594,598],top=[447,436,428,416,408,405,408,418,426,437],
  bx=[490,495,500,512,525,540,556,575,588,595,598],bot=[447,458,466,478,484,486.5,487,483,472,458,437],lash=LASH_L),
 dict(ir=(744,421,40.5,41),x=[702,705,710,720,740,765,782,795,802,804],top=[425,410,398,388,381,381,388,400,412,425],
  bx=[702,706,712,722,740,765,780,792,800,804],bot=[425,440,450,459,462,461,453,443,430,425],lash=LASH_R)]
lash=np.zeros((H,W),bool); iris=lash.copy(); opening=lash.copy()
for e in EYES:
    t=np.interp(xx[0],e['x'],e['top'],left=0,right=0); bo=np.interp(xx[0],e['bx'],e['bot'],left=0,right=0)
    op=(yy>=t)&(yy<=bo)&(bo>t+.5); opening|=op
    L=poly(e['lash'])&(lum<125)&(b<105); lash|=L
    cx,cy,rx,ry=e['ir']; iris|=(((xx-cx)/rx)**2+((yy-cy)/ry)**2<=1)&~L
eyeall=ni.binary_dilation(lash,iterations=2)|opening|iris
# ---- face / hair split
hair=lab==1
CORE=poly([(515,508),(530,494),(590,484),(604,440),(690,440),(700,464),(765,466),(765,500),(740,530),(660,553),(560,540)])
skinlike=(r-b<112)&(lum>150)
face=poly(FACE)&hair&(skinlike|CORE)&~eyeall
face=ni.binary_opening(face,iterations=1)|(face&CORE)
fl,n=ni.label(face); s=ni.sum(face,fl,range(n+1)); face=np.isin(fl,np.where(s>40)[0])&(fl>0)
low=face&(yy>500)
chin=ni.binary_dilation(low,iterations=9)&hair&(lum<120)&(yy>512)&(xx>522)&(xx<796)&(yy<562)
# keep only pixels directly under the face
chin&=ni.binary_dilation(low,structure=np.ones((13,1)),origin=(0,0))
face|=chin
face|=ni.binary_closing(face,structure=np.ones((11,3)))&hair&(yy>505)&(xx>520)&(xx<796)     # no gap between skin and chin line
# thin lines drawn on the skin (lid creases) belong to the face, not to the hair
crease=poly([(488,398),(520,380),(560,380),(590,396),(596,412),(570,402),(530,392)])|poly([(684,396),(700,372),(728,354),(770,352),(790,360),(757,362),(728,366),(702,384),(690,404)])
face|=crease&hair&~eyeall&((r-b)<175)
ear=poly([(852,400),(868,388),(888,400),(892,432),(872,462),(852,470)])
hr=hair&~face&~eyeall
U1=poly([(518,532),(560,548),(622,556),(620,584),(577,585),(570,594),(556,580),(570,571),(545,572),(528,562)])
U2=poly([(698,554),(750,536),(785,512),(795,498),(803,510),(792,545),(778,560),(766,592),(757,602),(745,589),(712,584),(702,576)])
RB=poly([(866,330),(905,318),(1115,560),(1115,665),(1060,665),(1000,640),(905,602),(872,560),(868,470)])
grow0=lambda m,n: ni.binary_dilation(m,iterations=n)
strands=poly(STR[0])|poly(STR[1])
Bcore=hr&((U1|U2)&(r<212)|(RB&~strands&~(ear&skinlike)&~grow0(ear&skinlike,3)))
Hm=hr&~Bcore&(yy<770)                                       # front hair
LOW=602
Bm=Bcore|(hr&(yy>LOW))                                      # back hair keeps every low strand
body=(lab==2); flower=(lab==3); rib=(lab==4)
def fill(src,region,shrink=2,blur=1.5):
    """RGBA of src plus region painted from the nearest pixels `shrink` inside src."""
    good=ni.binary_erosion(src,iterations=shrink) if shrink else src
    i=edt(~good); f=rgb[i[0],i[1]]
    reg=region&~src
    if blur:
        fb=np.stack([ni.gaussian_filter(f[...,k],blur) for k in range(3)],-1); f=fb
    out=np.zeros((H,W,4)); out[...,:3]=f; out[src,:3]=rgb[src]; out[...,3]=255*(src|reg)
    return out
def smooth(src,good,region,sig):
    """src plus region painted with the local mean colour of the `good` pixels (in a window, at 1/2 size)."""
    ys,xs=np.where(region|src|good); pad=20
    y0,y1,x0,x1=max(0,ys.min()-pad)//2*2,min(H,ys.max()+pad)//2*2,max(0,xs.min()-pad)//2*2,min(W,xs.max()+pad)//2*2
    w=(slice(y0,y1),slice(x0,x1)); half=lambda z: (z[::2,::2]+z[1::2,::2]+z[::2,1::2]+z[1::2,1::2])/4
    gm=good[w].astype(float); g0=half(gm); c0=[half(rgb[w][...,k]*gm) for k in range(3)]
    acc=np.zeros(g0.shape+(3,)); have=np.zeros(g0.shape,bool)
    for sg in (sig,sig*3,sig*9):
        g=ni.gaussian_filter(g0,sg/2); c=np.stack([ni.gaussian_filter(q,sg/2) for q in c0],-1)
        use=~have&(g>.02); acc[use]=(c/np.maximum(g,1e-6)[...,None])[use]; have|=use
    acc[~have]=[q.sum()/max(g0.sum(),1e-6) for q in c0]
    acc=np.stack([ni.zoom(acc[...,k],2,order=1) for k in range(3)],-1)
    out=np.zeros((H,W,4)); out[w+(slice(0,3),)]=acc; out[src,:3]=rgb[src]; out[...,3]=255*(src|region); return out
grow=lambda m,n: ni.binary_dilation(m,iterations=n)
sil=ni.binary_fill_holes(fg)
LY={}; JOBS={}
inner=ni.binary_erosion(fg,iterations=14)
i=edt(~ni.binary_erosion(Bcore,iterations=2)); 
D=lambda m: ni.distance_transform_edt(~m)
dBg=ni.distance_transform_edt(~bg); dHair=D(hr)
bf=(face|(Hm&(yy<LOW)))&(yy>430)&(xx>440)&(xx<900)&(D(face|body)<44)          # behind the face and the locks beside it
bf|=body&(yy<940)&(dBg>16)&((dHair<48)|(yy<800))                               # behind the dress
bf|=((rib&(dHair<60))|(Hm&(yy<LOW)&(D(rib)<30)))&(dBg>34)&(yy>300)            # behind the ribbon
bf&=~Bm
LY['back']=fill(Bm,bf&~(Hm&(yy>LOW)),1,2.5)
m=LY['back'][...,3]>0; m2=m&~Bm&(yy<LOW)
LY['back'][m2,:3]=np.stack([ni.gaussian_filter(rgb[i[0],i[1]][...,k],3) for k in range(3)],-1)[m2]
# painted hair: the shaded colour of the hair around it, without outlines
new=(LY['back'][...,3]>0)&~Bm; shade=smooth(new&False,(Bcore|(Bm&(r<215)))&(r>125)&(r-g>60),new,12)
LY['back'][new,:3]=shade[new,:3]*.92
# white gaps between the curls travel with the hair
gap=~fg&((ni.distance_transform_edt(dHair<24)>23.5)|np.isin(wl,gaps[1:]))&(D(body)>18)&(yy>100)
gl,gn=ni.label(gap); gap&=(ni.sum(gap,gl,range(gn+1))[gl]>60)
gap|=grow(gap&(xx>1040)&(yy>540)&(yy<700),26)&(rib|~fg)&(xx<1150)&(yy>560)&(yy<690)&(LY['back'][...,3]==0)&(dHair<40)
white=np.array([252,252,252.])
JOBS['ribbon']=lambda: fill(rib,grow(rib,18)&(flower|strands|(Hm&(xx>860)&(yy<430)))&fg,2,1)
chinz=(yy>530)&(yy<575)&(xx>624)&(xx<700)
JOBS['body']=lambda: fill(body,(grow(body,20)&chinz&face)|(grow(body,16)&Hm&(yy>585)&(yy<800)),4,1)
faceall=poly(FACE)|face
hl,hn=ni.label(Hm); hs=ni.sum(Hm,hl,range(hn+1))
specks=Hm&(hs[hl]<80)&poly(FACE); Hm&=~specks; face|=specks&skinlike
pure=ni.binary_erosion(face,iterations=2)&(lum>212)&(r-b<62)
JOBS['face']=lambda: smooth(face&~grow(opening,3),pure,(faceall|grow(opening,3)&face|(grow(faceall,5)&Hm&(yy<500)))&~Bcore,9)
eyeH=eyeall&(((xx<503)&(ni.distance_transform_edt(~Hm)<ni.distance_transform_edt(~face)))|(xx>796))
JOBS['hair']=lambda: fill(Hm,eyeH|(grow(Hm,16)&flower),2,1)
JOBS['flower']=lambda: fill(flower,np.zeros_like(flower),0,0)
# eyes: white without the iris, iris completed under the lid, lashes
scl=opening&~lash&~grow(iris,2)&(lum>150)&(r-b<70)
JOBS['white']=lambda: smooth(scl&False,ni.binary_erosion(scl,iterations=1),grow(opening,8),5)
ir=np.zeros((H,W,4))
for e in EYES:
    cx,cy,rx,ry=e['ir']; full=((xx-cx)/rx)**2+((yy-cy)/ry)**2<=1
    rim=((xx-cx)/rx)**2+((yy-cy)/ry)**2>.72
    vis=full&~grow(lash,2)&~hr&~(rim&(lum>165)&(r-b<110))
    j=edt(~vis); f=rgb[j[0],j[1]]; f=np.stack([ni.gaussian_filter(f[...,k],1) for k in range(3)],-1)
    ir[full,:3]=np.where(vis[...,None],rgb,f)[full]; ir[full,3]=255
LY['iris']=ir
JOBS['lash']=lambda: fill(lash,np.zeros_like(lash),0,0)
with ThreadPoolExecutor(7) as ex:
    fs={k:ex.submit(f) for k,f in JOBS.items()}
    for k,f in fs.items(): LY[k]=f.result()
order=['back','ribbon','body','face','hair','white','iris','lash','flower']
# check: the layers put together again must look like the sticker
C=Image.new('RGBA',(W,H),(90,130,170,255))
for k in order:
    im=Image.fromarray(LY[k].astype(np.uint8),'RGBA')
    if k in('white','iris'):
        o=LY[k].copy(); o[...,3]*=opening; C.alpha_composite(Image.fromarray(o.astype(np.uint8),'RGBA'))
    else: C.alpha_composite(im)
rc=np.array(C.convert('RGB')).astype(float); d=np.abs(rc-rgb).max(-1)*fg
print('rest-pose pixels off by >40:',int((d>40).sum()),'of',int(fg.sum()))

# ---- export: 3/4 size, cropped, with positions in source pixels
S=.75; man={'size':[W,H],'scale':S,'layers':{},'eyes':[]}
def save(k):
    A=LY[k].astype(np.float64).copy(); m=A[...,3]>0; ys,xs=np.where(m)
    x0,x1=max(0,xs.min()-6)//4*4,min(W,xs.max()+10)//4*4; y0,y1=max(0,ys.min()-6)//4*4,min(H,ys.max()+10)//4*4
    A=A[y0:y1,x0:x1]; q=edt(~m[y0:y1,x0:x1]); A[...,:3]=A[q[0],q[1],:3]      # colour bleed: no dark fringes
    c=A.astype(np.uint8); sz=(round((x1-x0)*S),round((y1-y0)*S))
    rgbi=Image.fromarray(c[...,:3]).resize(sz,Image.LANCZOS); ai=Image.fromarray(c[...,3]).resize(sz,Image.BILINEAR)
    im=rgbi.convert('RGBA'); im.putalpha(ai); im.save(os.path.join(OUT,k+'.webp'),quality=92,method=4,exact=True)
    return k,[int(v) for v in (x0,y0,x1-x0,y1-y0)]
for k,zone in (('hair',gap&(yy<=LOW)&~rib&(xx<860)),('back',gap&((yy>LOW)|(xx>=860)))):
    z=zone&(LY[k][...,3]==0); LY[k][z,:3]=white; LY[k][z,3]=255
with ThreadPoolExecutor(9) as ex: man['layers']=dict(ex.map(save,order))
for e in EYES:
    x0,x1=e['x'][0],e['x'][-1]; ch=np.interp(e['bx'],[x0,x1],[e['top'][0],e['top'][-1]])
    shut=[round(float(c+.62*(q-c)),1) for c,q in zip(ch,e['bot'])]
    man['eyes'].append({'x':e['x'],'top':e['top'],'bx':e['bx'],'bot':e['bot'],'shut':shut})
json.dump(man,open(os.path.join(OUT,'rig.json'),'w'),separators=(',',':'))
print('wrote %d layers to %s'%(len(order),OUT))
