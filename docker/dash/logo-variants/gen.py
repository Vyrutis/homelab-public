import sys,os
OUT=sys.argv[1]
INK="#14161b"
PAL={
 'orange':dict(b="#e8924a",d="#a85a22",l="#f6d9b0",e="#f2a9a0"),
 'grey':dict(b="#9aa3b0",d="#4d5563",l="#d9dde3",e="#e8a9b0"),
 'brown':dict(b="#a9794d",d="#4e3220",l="#e3c9a2",e="#e8a9a0"),
 'cream':dict(b="#e9cf9b",d="#b88a4a",l="#fbf0d8",e="#f0aaa4"),
 'blue':dict(b="#8ea3bd",d="#3f4d63",l="#d6dfeb",e="#e8a9b8"),
}
def rack(y,h=26,body="#262a33",edge="#3b4150",led="#7bd3a0",led2=None,slot="#3b4150",x=10,w=76):
    s=f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{body}" stroke="{edge}" stroke-width="1.5"/>'
    s+=f'<rect x="{x+10}" y="{y+8}" width="26" height="3.2" rx="1.6" fill="{slot}"/><rect x="{x+10}" y="{y+15}" width="18" height="3.2" rx="1.6" fill="{slot}"/>'
    s+=f'<circle cx="{x+w-12}" cy="{y+h/2}" r="2.8" fill="{led}"/>'
    if led2: s+=f'<circle cx="{x+w-22}" cy="{y+h/2}" r="2.8" fill="{led2}"/>'
    return s
def racks(**k):
    k2=dict(k); 
    return rack(72,**k)+rack(99,**{**k2,'led':k.get('led2') or k.get('led')})
def head(p,eyes='closed',sc=1.0,stroke=1.7,outline=True):
    st=f'stroke="{INK}" stroke-width="{stroke}" stroke-linejoin="round"' if outline else ''
    g=f'<g transform="scale({sc})">'
    g+=f'<path d="M-13.5 -4 L-11.5 -19 L-2.5 -10Z M2.5 -10 L11.5 -19 L13.5 -4Z" fill="{p["b"]}" {st}/>'
    g+=f'<path d="M-11.3 -8 L-10.6 -15 L-5.5 -10Z M5.5 -10 L10.6 -15 L11.3 -8Z" fill="{p["e"]}"/>'
    g+=f'<ellipse cx="0" cy="0" rx="14.5" ry="11.5" fill="{p["b"]}" {st}/>'
    g+=f'<path d="M0 -11 V-5.5 M-4.6 -10.3 L-3.4 -6.2 M4.6 -10.3 L3.4 -6.2" stroke="{p["d"]}" stroke-width="1.8" stroke-linecap="round" fill="none"/>'
    g+=f'<path d="M-14 0.5 H-9.5 M-13.4 4 L-9.2 3 M14 0.5 H9.5 M13.4 4 L9.2 3" stroke="{p["d"]}" stroke-width="1.6" stroke-linecap="round" fill="none"/>'
    g+=f'<ellipse cx="0" cy="4.5" rx="6.5" ry="4.4" fill="{p["l"]}"/>'
    if eyes=='closed':
        g+=f'<path d="M-9 -0.5 q3.2 3.2 6.4 0 M2.6 -0.5 q3.2 3.2 6.4 0" fill="none" stroke="{INK}" stroke-width="1.7" stroke-linecap="round"/>'
    elif eyes=='open':
        g+=f'<ellipse cx="-5.8" cy="-0.5" rx="2.8" ry="3.2" fill="#f3e07a" stroke="{INK}" stroke-width="1"/><ellipse cx="5.8" cy="-0.5" rx="2.8" ry="3.2" fill="#f3e07a" stroke="{INK}" stroke-width="1"/><ellipse cx="-5.8" cy="-0.3" rx="1" ry="2.4" fill="{INK}"/><ellipse cx="5.8" cy="-0.3" rx="1" ry="2.4" fill="{INK}"/>'
    elif eyes=='sleepy':
        g+=f'<path d="M-9 0 q3.2 -3 6.4 0 M2.6 0 q3.2 -3 6.4 0" fill="none" stroke="{INK}" stroke-width="1.7" stroke-linecap="round"/>'
    g+=f'<path d="M-1.9 3.3 h3.8 l-1.9 2.2Z" fill="#d97a86"/><path d="M0 5.5 v1 M0 6.5 q-2 1.6 -3.6 0.4 M0 6.5 q2 1.6 3.6 0.4" fill="none" stroke="{INK}" stroke-width="1" stroke-linecap="round"/>'
    return g+'</g>'
def tail(path,p,w=5.6,ring=True):
    s=f'<path d="{path}" fill="none" stroke="{INK}" stroke-width="{w+3.2}" stroke-linecap="round"/><path d="{path}" fill="none" stroke="{p["b"]}" stroke-width="{w}" stroke-linecap="round"/>'
    if ring: s+=f'<path d="{path}" fill="none" stroke="{p["d"]}" stroke-width="{w}" stroke-dasharray="3 5.5" stroke-linecap="butt"/>'
    return s
def stripes(xs,y1,y2,p,w=2.4,lean=2):
    return ''.join(f'<path d="M{x} {y1} L{x+lean} {y2}" stroke="{p["d"]}" stroke-width="{w}" stroke-linecap="round"/>' for x in xs)
def zz(x,y,c="#9096a3"):
    return f'<path d="M{x} {y} h6 l-6 7 h6 M{x+10} {y-10} h4.5 l-4.5 5.5 h4.5" fill="none" stroke="{c}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
cid=[0]
def clip(d):
    cid[0]+=1; i=f"c{cid[0]}"; return i,f'<clipPath id="{i}"><path d="{d}"/></clipPath>'
def body(d,p,xs,y1,y2,belly=None,lean=2):
    i,c=clip(d)
    s=c+f'<path d="{d}" fill="{p["b"]}"/><g clip-path="url(#{i})">{stripes(xs,y1,y2,p,lean=lean)}{belly or ""}</g><path d="{d}" fill="none" stroke="{INK}" stroke-width="1.8" stroke-linejoin="round"/>'
    return s
def svg(inner,name,vb="0 0 96 128"):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" role="img" aria-label="{name}"><title>{name}</title>{inner}</svg>'

V=[]
# 1 sleeper loaf, ringed tail down the front
p=PAL['orange']
V.append(("Sleeper","Orange tabby loafing on top, eyes shut, tail hanging down the front, classic dark racks",
 racks()+
 '<g transform="translate(48 72)">'+tail("M30 -8 C44 -6 44 14 36 26",p)+
 body("M-31 0 C-31 -17 -14 -23 4 -22 C24 -21 33 -10 33 0Z",p,[-8,0,8,16,24],-24,-6)+
 '<g transform="translate(-17 -12)">'+head(p,'closed')+'</g>'+zz(14,-30)+'</g>'))
# 2 front sitter, grey tabby
p=PAL['grey']
V.append(("Sitter","Grey tabby sitting upright, facing you, eyes open, tail curled up, blue-accent racks",
 racks(edge="#44506a",led="#6fb6ff",led2="#7bd3a0")+
 '<g transform="translate(48 72)">'+tail("M13 -3 C34 -1 36 -22 27 -29",p)+
 body("M-14 0 C-18 -14 -12 -30 0 -30 C12 -30 18 -14 14 0Z",p,[-12,-6,6,12],-30,-12,
   belly=f'<ellipse cx="0" cy="-8" rx="6" ry="11" fill="{p["l"]}"/>')+
 f'<path d="M-6 0 V-8 M6 0 V-8" stroke="{INK}" stroke-width="1.4"/>'+
 '<g transform="translate(0 -37)">'+head(p,'open',1.1)+'</g></g>'))
# 3 dangler, brown tabby lying on belly paws hanging off front
p=PAL['brown']
V.append(("Dangler","Brown tabby sprawled on the rack, front paws and tail dangling over the edge, sleepy eyes",
 racks(edge="#4a4036",led="#f2b25c",led2="#7bd3a0")+
 '<g transform="translate(48 72)">'+tail("M-30 -6 C-44 -4 -44 12 -38 24",p)+
 body("M-32 0 C-34 -12 -20 -19 0 -19 C20 -19 32 -12 30 0Z",p,[-24,-14,-4,6,16],-20,-6)+
 f'<ellipse cx="17" cy="4" rx="4.4" ry="5.6" fill="{p["b"]}" stroke="{INK}" stroke-width="1.6"/><ellipse cx="28" cy="4" rx="4.4" ry="5.6" fill="{p["b"]}" stroke="{INK}" stroke-width="1.6"/>'+
 '<g transform="translate(22 -17)">'+head(p,'sleepy',0.95)+'</g>'+zz(-6,-32)+'</g>'))
# 4 peeker, cream tabby head over top edge
p=PAL['cream']
V.append(("Peeker","Cream tabby peeking over the top edge, big eyes, two paws gripping, warm-orange racks",
 racks(edge="#5a4a3a",body="#2c2823",led="#f2b25c",led2="#e87a5a",slot="#4a4036")+
 '<g transform="translate(48 72)"><g transform="translate(0 -16)">'+head(p,'open',1.55,1.4)+'</g>'+
 ''.join(f'<ellipse cx="{x}" cy="-1" rx="6.2" ry="4.2" fill="{p["b"]}" stroke="{INK}" stroke-width="1.6"/><path d="M{x-2} -3 v3 M{x+2} -3 v3" stroke="{p["d"]}" stroke-width="1.2" stroke-linecap="round"/>' for x in (-11,11))+'</g>'))
# 5 wrapped: blue tabby sitting, tail wrapped over its feet
p=PAL['blue']
V.append(("Wrapped","Blue-grey tabby sitting calmly with its tail wrapped around its front paws, eyes half closed, light-slate racks",
 racks(body="#3a4150",edge="#5a6478",led="#7bd3a0",led2="#9db8f5",slot="#566074")+
 '<g transform="translate(48 72)">'+
 body("M-16 0 C-20 -14 -14 -28 0 -28 C14 -28 20 -14 16 0Z",p,[-12,-6,6,12],-28,-10,
   belly=f'<ellipse cx="0" cy="-9" rx="6" ry="10" fill="{p["l"]}"/>')+
 tail("M17 -2 C8 5 -10 5 -19 -1",p,5.6)+
 '<g transform="translate(0 -35)">'+head(p,'sleepy',1.1)+'</g></g>'))
# 6 curled ball, orange tabby
p=PAL['orange']
V.append(("Curl","Orange tabby curled into a round ball, nose tucked under the tail, dark racks with a red LED",
 racks(led="#ff7a7a",led2="#7bd3a0")+
 '<g transform="translate(48 72)">'+
 body("M-27 0 C-31 -18 -16 -30 0 -30 C16 -30 31 -18 27 0Z",p,[-18,-10,-2,6,14,22],-30,-8,lean=3)+
 f'<path d="M-24 -6 C-14 -14 4 -16 20 -8" fill="none" stroke="{p["d"]}" stroke-width="2.2" stroke-linecap="round"/>'+
 '<g transform="translate(-14 -19) rotate(-12)">'+head(p,'closed',0.8,1.9)+'</g>'+
 tail("M27 -2 C16 4 -10 4 -22 -2",p,5.4)+zz(14,-36)+'</g>'))
# 7 walker side view, grey tabby facing right
p=PAL['grey']
V.append(("Prowler","Grey tabby walking across the top of the rack, tail high with a curl, white-and-teal racks",
 racks(edge="#3d5a5a",led="#5fd6c8",led2="#9db8f5")+
 '<g transform="translate(48 72)">'+tail("M-24 -14 C-38 -16 -34 -34 -28 -34",p)+
 ''.join(f'<path d="M{x} -10 V0" stroke="{INK}" stroke-width="7" stroke-linecap="round"/><path d="M{x} -10 V0" stroke="{p["b"]}" stroke-width="4.4" stroke-linecap="round"/>' for x in (-18,-10,12,20))+
 body("M-27 -8 C-27 -22 -10 -24 4 -24 C20 -24 26 -18 26 -9 C26 -2 20 -2 4 -2 C-12 -2 -27 -2 -27 -8Z",p,[-18,-10,-2,6,14],-24,-10)+
 '<g transform="translate(30 -22)">'+head(p,'open',0.98)+'</g></g>'))
# 8 awake loaf looking at LED
p=PAL['brown']
V.append(("Watcher","Brown tabby loaf, eyes wide open and ears up, tail tucked, sage-green racks",
 racks(body="#27302b",edge="#415248",led="#7bd3a0",led2="#f2b25c",slot="#415248")+
 '<g transform="translate(48 72)">'+
 body("M-32 0 C-32 -16 -16 -23 2 -22 C22 -21 32 -10 32 0Z",p,[-12,-4,4,12,20,28],-24,-8)+
 f'<ellipse cx="-30" cy="-2" rx="5" ry="3.4" fill="{p["b"]}" stroke="{INK}" stroke-width="1.5"/>'+
 '<g transform="translate(-10 -17)">'+head(p,'open',1.12)+'</g>'+
 tail("M30 -3 C40 -4 40 -14 34 -16",p,5)+'</g>'))
# 9 flat bold icon (no outlines), cream tabby sitting, legible small
p=PAL['orange']
V.append(("Flat","Bold flat version without outlines so it stays readable at tab size: orange tabby sitting, navy racks",
 racks(body="#1f3350",edge="#2f4a72",led="#7bd3a0",led2="#f2b25c",slot="#2f4a72")+
 '<g transform="translate(48 72)">'+
 f'<path d="M14 -2 C34 0 36 -22 26 -28" fill="none" stroke="{p["b"]}" stroke-width="7" stroke-linecap="round"/><path d="M14 -2 C34 0 36 -22 26 -28" fill="none" stroke="{p["d"]}" stroke-width="7" stroke-dasharray="3.5 6" />'+
 f'<path d="M-15 0 C-19 -14 -13 -30 0 -30 C13 -30 19 -14 15 0Z" fill="{p["b"]}"/><path d="M-12 -14 H-4 M-13 -8 H-5 M12 -14 H4 M13 -8 H5" stroke="{p["d"]}" stroke-width="2.6" stroke-linecap="round"/><ellipse cx="0" cy="-8" rx="5.5" ry="9.5" fill="{p["l"]}"/>'+
 '<g transform="translate(0 -38)">'+head(p,'open',1.25,outline=False)+'</g></g>'))
# 10 big-face badge, silver/blue tabby head only on top
p=PAL['grey']
V.append(("Badge","Just the big tabby face on top of two racks, the most readable as a tiny tab icon",
 racks(led="#7bd3a0",led2="#9db8f5")+
 '<g transform="translate(48 50)">'+head(p,'open',2.0,1.15)+'</g>'))
for i,(n,d,s) in enumerate(V,1):
    open(f"{OUT}/{i:02d}-{n.lower()}.svg","w").write(svg(s,f"Homelab logo {i} {n}"))
import json;json.dump([(i+1,n,d) for i,(n,d,s) in enumerate(V)],open(f"{OUT}/meta.json","w"))
