// Millimetres. Assembly coordinates: +Z front, +Y toward USB.
part="assembly"; // assembly | exploded | rear | wiring | soundpath | body | lid | horn
$fn=96;
eps=0.03;
pack=[62.5,47,16.5]; // seller nominal; allow for moulding and tape
body_r=max(42,sqrt(pack.x*pack.x+pack.y*pack.y)/2+3.4);
wall=2.2;
deck=pack.z+3; // underside of the electronics bay, top of the battery recess
pcb_z=deck+9.8;
rim=pcb_z+18.3;
panel=2.4;
holes=[[-16,-24],[4,24],[4,-25]];
key=[-19.5,-12];
mic=[20.25,-14];
voice=[10,12];
speaker=[30,20,9];
speaker_gap=.8;  // each side of the rigid speaker frame
seat=11.5;
pod=seat+6-panel;
lid_gap=.5;      // radial slip-fit allowance at the three centring tabs
guide_depth=1.6;
fasteners=[for(a=[-65,55,172]) [(body_r-5)*cos(a),(body_r-5)*sin(a)]];
green=[.07,.30,.27]; pale=[.86,.77,.60]; brass=[.82,.54,.21]; dark=[.16,.14,.13];
module at(p,z){translate([p.x,p.y,z]) children();}
module rounded(w,h,r,z) {
    linear_extrude(z) offset(r=r) square([w-2*r,h-2*r],center=true);
}
module bead(r,z,d=.7) {
    translate([0,0,z]) rotate_extrude() translate([r,0]) circle(r=d,$fn=16);
}
module through(p,z,h,d=3){at(p,z) cylinder(d=d,h=h);}
// Minibox-style cylindrical glued M2.5 insert pocket above the screw-tip relief.
module pillar(p,top,base) {
    at(p,base) difference(){
        cylinder(r=4.2,h=top-base);
        translate([0,0,top-base-7]) cylinder(d=3,h=7+eps);
        translate([0,0,top-base-5.2]) cylinder(d=4.7,h=5.2+eps);
    }
}
module foot(angle,span){
    rotate([0,0,angle-span/2]) rotate_extrude(angle=span)
        polygon([[body_r-3.1,0],[body_r-.8,0],[body_r,1.2],
                 [body_r,deck+.1],[body_r-3.1,deck+.1]]);
}
wire_slot=[-18.5,31.5];
module body() {
    difference(){
        union(){
            difference(){
                translate([0,0,deck]) cylinder(r=body_r,h=rim-deck);
                translate([0,0,deck+2.4]) cylinder(r=body_r-wall,h=rim);
            }
            // Front and rear aprons shield the pack; the left opening clears its sliding lid.
            foot(-90,98); foot(90,98); foot(0,42);
            for(p=holes) pillar(p,pcb_z,deck+2.39);
            for(p=fasteners) pillar(p,rim,deck+2.39);
            for(z=[deck+1.4,rim-3]) bead(body_r-.3,z,.5);
        }
        // Battery wire feeds through the deck beside the glued box.
        at(wire_slot,deck-.1) rounded(8,5,2,3);
        at([wire_slot.x+5.8,wire_slot.y],deck-.1) rounded(2.4,4,1,3);
        at([-7.38,body_r-1],pcb_z+1.6+8.5+2.5)
            cube([14,14,8],center=true);
    }
}
module face(){
    difference(){
        union(){
            cylinder(r=body_r,h=panel);
            bead(body_r-.65,1.25,.75);
            for(a=[0,90,220]) rotate([0,0,a-12]) rotate_extrude(angle=24)
                polygon([[body_r-wall-lid_gap-1.6,-guide_depth],[body_r-wall-lid_gap-.4,-guide_depth],
                         [body_r-wall-lid_gap,-guide_depth+.5],[body_r-wall-lid_gap,eps],
                         [body_r-wall-lid_gap-1.6,eps]]);
            at(voice,0) hull(){
                rounded(38,28,4,1);
                translate([0,0,pod]) rounded(34.8,24.8,3,panel);
            }
            at(voice,pod+panel-.1) difference(){cylinder(r=11.4,h=2);cylinder(r=9.1,h=2.1);}
            at(mic,-3.2) difference(){cylinder(d=8,h=3.3);cylinder(d=4,h=3.4);}
        }
        at(voice,-eps) {
            w=speaker.x+2*speaker_gap; h=speaker.y+2*speaker_gap;
            rounded(w,h,1,seat+2*eps);
            hull(){rounded(w+2,h+2,1.5,eps); translate([0,0,1.2]) rounded(w,h,1,eps);}
        }
        // Only the rigid perimeter sits on the shoulder. Plenum stays open into the horn.
        at(voice,seat-eps) hull(){
            rounded(27,17,2,eps);
            translate([0,0,6]) cylinder(d=17,h=2*eps);
        }
        at(voice,pod+panel-eps) cylinder(d=17,h=2.4);
        at(key,-eps) rounded(20.4,20.4,1.8,panel+.2);
        through(mic,-4,8,2.6);
        for(p=fasteners) through(p,-eps,panel+.3);
    }
}
// The circular spigot stays vertical; the bend points toward the listener (-Y).
steps=60; sides=144;
spigot=3; bend_r=37; tilt=68; bell_end=15; shell=1.55;
arc_len=bend_r*tilt*PI/180;
function petal(t,a)=
    let(s=t*(spigot+arc_len+bell_end), u=max(0,(s-spigot)/(arc_len+bell_end)),
        angle=min(tilt,max(0,s-spigot)/bend_r*180/PI), straight=max(0,s-spigot-arc_len),
        lobe=pow((1+cos(6*a))/2,.75),
        r=8.8+6*pow(u,1.65)+15.2*pow(u,2.5)+14*lobe*pow(u,2.8),
        curl=(5*lobe-1)*pow(u,4),
        y=-bend_r*(1-cos(angle))-(straight+curl)*sin(angle),
        z=min(spigot,s)+bend_r*sin(angle)+(straight+curl)*cos(angle))
    [r*cos(a), y+r*sin(a)*cos(angle), z+r*sin(a)*sin(angle)];
// Offset along the surface normal rather than radially: steep petals retain wall thickness.
function ring(t,a,inside)= !inside ? petal(t,a) :
    let(n=cross(petal(t,a+.02)-petal(t,a-.02),
                petal(min(1,t+.0001),a)-petal(max(0,t-.0001),a)))
    petal(t,a)-shell*n/norm(n);
function idx(t,a,s)=s*(steps+1)*sides+t*sides+(a%sides);
module horn(){
    polyhedron(points=[for(s=[0:1],i=[0:steps],j=[0:sides-1]) ring(i/steps,360*j/sides,s==1)],
        faces=concat(
            [for(i=[0:steps-1],j=[0:sides-1],s=[0:1],tri=[0:1])
                let(a=idx(i,j,s),b=idx(i,j+1,s),c=idx(i+1,j+1,s),d=idx(i+1,j,s))
                s==0?(tri==0?[a,d,c]:[a,c,b]):(tri==0?[a,b,c]:[a,c,d])],
            [for(i=[0,steps],j=[0:sides-1])
                let(a=idx(i,j,0),b=idx(i,j+1,0),c=idx(i,j+1,1),d=idx(i,j,1))
                i==0?[a,b,c,d]:[a,d,c,b]]),convexity=12);
}
module keycap(){
    hull() {rounded(18,18,2.4,1.4);translate([0,0,5]) rounded(14,14,2.0,1);}
}
module battery(){
    color(dark) translate([0,0,deck-pack.z]) rounded(pack.x,pack.y,2,pack.z);
    color([.27,.25,.23]) translate([0,0,deck-pack.z-.3]) rounded(pack.x-2,pack.y-2,2,.4);
    color([.35,.34,.31]) at([pack.x*.35,0],deck-pack.z-.7) cube([4,8,1],center=true);
}
module electronics(){
    color([.08,.40,.28]) difference(){cylinder(d=68,h=1.6); for(p=holes) through(p,-.1,2);}
    for(b=[[-7.38,7.84,18,23.5],[13.62,8,21,16],[-1.5,-16.35,18,17.8]]){
        color([.12,.35,.44]) at([b.x,b.y],10.1) rounded(b[2],b[3],1,1.6);
    }
    for(row=[[-15,7.84,2.6,22.9],[.24,7.84,2.6,22.9],[13.62,0,17.8,2.6],
             [-10,-16.35,2.6,15.2],[mic.x-3.81,-14,2.6,7.62],[mic.x+3.81,-14,2.6,7.62]])
        at([row.x,row.y],1.6+4.25) color(dark) cube([row[2],row[3],8.5],center=true);
    color([.60,.65,.66]) at([-7.38,18],12.6) cube([9,7,3.4],center=true);
    color([.65,.65,.62]) at([0,-16.35],12.1) cube([13,14,1.4],center=true);
    color([.18,.31,.35]) at(mic,10.1) cylinder(d=16,h=1.6);
    color(brass) at(mic,11.7) cylinder(d=4,h=1.2);
    color(dark) at(key,1.6) rounded(15.6,15.6,1,11.5);
    color(dark) at([14,15],2.65) cube([3,3,2.1],center=true);
    color([.38,.39,.39]) at([21.5,15],3.6) cube([5,5,4],center=true);
    color([.22,.25,.26]) at([27.55,-2],1.6) cylinder(d=6.3,h=11.2);
    color([.16,.22,.21]) at([-21.05,17.8],1.6) rounded(5.5,10,.4,5);
}
module harness(){
    for(i=[0:1]) {
        x=-19.8-2.5*i;
        pts=[[x,22,deck-3],[x,27,deck-3],[wire_slot.x-i*1.6,wire_slot.y,deck-1.6],
             [wire_slot.x-i*1.6,wire_slot.y,pcb_z+3.6],[x,27,pcb_z+4],[x,22,pcb_z+4]];
        color(i?dark:[.8,.12,.08]) for(j=[1:len(pts)-1]) hull(){
            translate(pts[j-1]) sphere(d=1.4,$fn=14);
            translate(pts[j]) sphere(d=1.4,$fn=14);
        }
    }
}
module assembly(gap=0){
    translate([0,0,-gap*.45]) battery();
    color(green) body();
    translate([0,0,pcb_z+gap]) electronics();
    if(gap==0) harness();
    color(pale) at(key,pcb_z+15+gap) keycap();
    color(dark) at(voice,rim+seat-speaker.z+gap*1.65) rounded(speaker.x,speaker.y,1.4,speaker.z);
    color(pale) translate([0,0,rim+gap*2]) face();
    color(brass) at(voice,rim+pod+panel+gap*2.8) horn();
}
module sound_half(){intersection(){children(); translate([-90,-80,-10]) cube([voice.x+90,160,210]);}}
if(part=="body") body();
else if(part=="lid") translate([0,0,3.2]) face();
else if(part=="horn") horn();
else if(part=="exploded") assembly(27);
else if(part=="rear") rotate([180,0,0]) assembly();
else if(part=="wiring") {
    // Cut away just the rear wall in this view to reveal the terminal and feedthrough.
    color(pale) difference(){body();translate([-50,24,deck+2.41]) cube([100,30,50]);}
    battery();translate([0,0,pcb_z]) electronics();harness();
}
else if(part=="soundpath") {
    // Bisect along the curved duct centreline. These cuts are preview-only.
    color(pale) sound_half() translate([0,0,rim]) face();
    color(brass) sound_half() at(voice,rim+pod+panel) horn();
    color(dark) sound_half() at(voice,rim+seat-speaker.z) rounded(speaker.x,speaker.y,1.4,speaker.z);
}
else if(part=="assembly") assembly();
else assert(false,"unknown part");
