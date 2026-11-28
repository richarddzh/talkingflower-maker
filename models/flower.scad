// Millimetres. Assembly coordinates: +Z up, -Y front, +Y toward USB.
include <carrier-interface.scad>
part="assembly"; // assembly | exploded | rear | wiring | soundpath | body | lid | horn
preview_meshes=false; // export.py uses the finished solids for the illustrated guide
$fn=96;
eps=0.03;
pack=[62.5,47,16.5]; // seller nominal; allow for moulding and tape
body_r=max(42,sqrt(pack.x*pack.x+pack.y*pack.y)/2+3.4);
wall=2.2;
deck=pack.z+3; // underside of the electronics bay, top of the battery recess
pcb_z=deck+9.8;
rim=pcb_z+18.3;
panel=2.4;
board_r=39;
usb_face=pcb_J8.y+3.675;
board_shift=0;
pcb_offset=[0,board_shift];
function on_board(p)=p+pcb_offset;
module board_pose(z){at(pcb_offset,z) children();}
board_holes=[pcb_H1,pcb_H2,pcb_H3];
holes=[for(p=board_holes) on_board(p)];
key=pcb_SW1;
mic=(pads_J6[1]+pads_J7[1])/2;
c3_at=pads_J1[0]+[7.62,-10.16];
tf_at=(pads_J4[0]+pads_J4[5])/2+[7.75,0];
boot=c3_at+[-6.02,1.46]; // estimated from Waveshare's pinout image
speaker_at=[0,22];
voice=speaker_at;
horn_yaw=0;
speaker=[30,20,7]; // H2030Y07: thickness 7 +/-0.2
speaker_gap=.8;  // each side of the rigid speaker frame
pcb_top=pcb_z+1.6;
socket_max=8.7;
amp_stack=socket_max+15; // includes module board, terminals and plug, measured from carrier top
wire_bend=10;
amp_clear_z=pcb_top+amp_stack+wire_bend+1.5-rim;
amp_at=(pads_J3[0]+pads_J3[6])/2+[-7.5,0];
// Raise the speaker and throat together: the front petals must clear a finger
// on a tall stock cap. The acoustic coupling itself stays only 4.5 mm high.
finger_lift=18.9;
seat=pcb_top+13+1.5+7.2+.5+finger_lift-rim;
horn_mount=seat+4.5;
key_lip=pcb_top+15.6-rim;
cap_height=10; // replaceable commercial 1u cap envelope, preview only
cap_engagement=3;
key_stem=15.1;
key_travel=4.3;
lid_gap=.5;      // radial slip-fit allowance at the three centring tabs
guide_depth=1.6;
// All six screws are M2.5 × 8. Only the L screws enter from the underside.
fasteners=[[-6.7,-36.6],[36.35,-7.7],[-36,-7.4]];
lid_head_z=deck; lid_mouth_z=deck+2.4+.4; // rim seats before any post can bottom on the deck
lid_print_z=rim-lid_mouth_z; // three coplanar post ends on the bed; rear bezel is higher
lid_boss_r=3.65; lid_boss_limit=body_r-1.85; lid_boss_slip=.5;
lid_access_d=6.8; lid_screw_len=8;
// Minibox f2a5e5e: cap through-hole, cylindrical glued nut, then narrower tip relief.
screw_hole_d=3.0; insert_d=4.7; insert_depth=5.2; tip_d=2.8;
tip_depth=7; // for the local 8 mm screws, not Minibox's 10 mm shell screws
assert(min([for(p=fasteners) lid_boss_limit-norm(p)-2.35])>1,"L insert sidewall");
lid_engagement=lid_screw_len-(lid_mouth_z-lid_head_z);
assert(lid_engagement>=5 && lid_engagement<tip_depth-1.5,"L screw reach / tip clearance");
green=[.07,.30,.27]; pale=[.86,.77,.60]; brass=[.82,.54,.21]; dark=[.16,.14,.13];
module at(p,z){translate([p.x,p.y,z]) children();}
module rounded(w,h,r,z) {
    linear_extrude(z) offset(r=r) square([w-2*r,h-2*r],center=true);
}
module through(p,z,h,d=screw_hole_d){at(p,z) cylinder(d=d,h=h);}
// Build the three driver wells from the bed; no suspended first ring under the deck.
module lid_foot(i){
    at(fasteners[i],0) intersection(){
        cylinder(r=4.5,h=lid_head_z+eps);
        // The front well faces the pack: retain a 0.8 mm land around the Ø6.8 bore.
        translate([-5,-5,0]) cube([10,i==0?9.2:10,lid_head_z+eps]);
    }
}
module lid_body_cut(i){
    p=fasteners[i];
    through(p,-eps,lid_head_z+eps,lid_access_d);
    through(p,lid_head_z-eps,2.4+2*eps);
    // A local straight flute rather than thinning the entire shell.
    intersection(){
        cylinder(r=lid_boss_limit+lid_boss_slip,h=rim+eps);
        at(p,deck+2.4) cylinder(r=lid_boss_r+lid_boss_slip,h=rim-deck);
    }
}
module lid_insert(i){
    translate([0,0,-rim]) intersection(){
        cylinder(r=lid_boss_limit,h=rim+eps);
        at(fasteners[i],lid_mouth_z) cylinder(r=lid_boss_r,h=rim-lid_mouth_z+eps);
    }
}
module nut_socket(){
    translate([0,0,-eps]){
        cylinder(d=insert_d,h=insert_depth+eps);
        cylinder(d=tip_d,h=tip_depth+eps);
    }
}
module lid_insert_cut(i){at(fasteners[i],lid_mouth_z-rim) nut_socket();}
// Minibox-style cylindrical glued M2.5 insert pocket above the screw-tip relief.
module pillar(p,top,base,r=4.2) {
    at(p,base) difference(){
        cylinder(r=r,h=top-base);
        translate([0,0,top-base]) rotate([180,0,0]) nut_socket();
    }
}
// Carry the flower's width down to the table instead of resting on a narrow
// decorative foot. The shallow lower chamfer relieves the first layer.
module pot_loft(inset=0){
    r=body_r-inset;
    rotate_extrude() polygon([[0,-inset*.02],[r-.4,-inset*.02],
                              [r,.4],[r,deck+.15],[0,deck+.15]]);
}
module pot_foot(){
    difference(){
        pot_loft();
        pot_loft(2.2);
        // Keep the rectangular tolerance envelope at the front corners, even
        // where the curved profile blends into the cylindrical upper deck.
        translate([-24.6,-32.35,-eps]) cube([49.2,64.7,deck+eps]);
        // Full-width, straight rear cover exit; no sill at tabletop level.
        translate([-(pack.y+3.4)/2,0,-eps]) cube([pack.y+3.4,body_r+2,deck+eps]);
    }
}
wire_slot=[-37.7,5];
usb_z=pcb_z+1.6+1.65; // J8 centre, not the native receptacle on the C3 mezzanine
panel_face=board_shift+usb_face;
usb_port=[12.2,7.8]; // the plug overmould stops outside, not inside a tunnel
module port_frame(){children();} // external mating direction = rear (+Y)
module port_slice(radius,w,h,depth) {
    translate([0,radius,usb_z]) rotate([90,0,0]) rounded(w,h,1.9,depth);
}
module usb_passage(){
    // Drop the assembled tongue and connector straight down with the lid off.
    translate([-8.4,body_r-5,pcb_z-.6]) cube([16.8,9,rim-pcb_z+1]);
}
module body() {
    difference(){
        union(){
            difference(){
                translate([0,0,deck]) cylinder(r=body_r,h=rim-deck);
                translate([0,0,deck+2.4]) cylinder(r=body_r-wall,h=rim);
            }
            pot_foot();
            for(p=holes) pillar(p,pcb_z,deck+2.39);
            for(i=[0:2]) lid_foot(i);
        }
        // Battery wire feeds through the deck beside the glued box.
        at(wire_slot,deck-.1) rounded(4,8,1.6,3);
        at(wire_slot+[.6,7.5],deck-.1) rounded(4,2.4,1,3);
        usb_passage();
        for(i=[0:2]) lid_body_cut(i);
    }
}
module usb_bezel(){
    // This integral lid skirt closes the insertion notch above the lower USB port.
    difference(){
        intersection(){
            translate([-8.05,body_r-2.4,pcb_z-.25-rim]) cube([16.1,2.4,rim-pcb_z+.4]);
            cylinder(r=body_r,h=2*rim,center=true);
        }
        translate([0,0,-rim]){
            port_slice(body_r+1,usb_port.x,usb_port.y,5);
            translate([-7,body_r-4,pcb_z-.55]) cube([14,6,2.7]);
        }
    }
}
module key_recess(width,delta=0){
    intersection(){
        rounded(width,width,2.8,delta+eps);
        // Stop the ramp before the speaker's west wall and the C3 housing.
        translate([-30,-30,-eps]) cube([41.3,41.65,delta+3*eps]);
    }
}
module dished_key(cut=false){
    at(on_board(key),0){
        h=cut?key_lip:key_lip-1.6;
        hull(){
            translate([0,0,h]) rounded(cut?22.2:23.4,cut?22.2:23.4,.75,eps);
            translate([0,0,cut?panel:0]) key_recess(cut?26.4:28.4,.15);
        }
        if(cut) translate([0,0,panel-eps]) key_recess(26.4,9);
    }
}
module speaker_plenum(outer=false){
    at(speaker_at,0) hull(){
        translate([0,0,outer?0:seat-eps])
            rounded(outer?34.4:27,outer?24.4:17,2,outer?seat+1.5:eps);
        translate([0,0,horn_mount-(outer?1.5:eps)])
            cylinder(r=outer?11.2:8.5,h=outer?1.5:2*eps);
    }
}
module face(){
    difference(){
        union(){
            rotate_extrude() polygon([[0,0],[body_r,0],[body_r,panel-.45],
                                      [body_r-.45,panel],[0,panel]]);
            for(i=[0:2]) lid_insert(i);
            for(a=[43,125,230]) rotate([0,0,a-12]) rotate_extrude(angle=24)
                polygon([[body_r-wall-lid_gap-1.6,-guide_depth],[body_r-wall-lid_gap-.4,-guide_depth],
                         [body_r-wall-lid_gap,-guide_depth+.5],[body_r-wall-lid_gap,eps],
                         [body_r-wall-lid_gap-1.6,eps]]);
            usb_bezel();
            intersection(){
                dished_key();
                translate([0,0,-4]) cylinder(r=body_r-wall-lid_gap,h=4+eps);
            }
            speaker_plenum(true);
            at(amp_at,0) hull(){
                rounded(26.5,27.5,3,1);
                translate([0,0,amp_clear_z]) rounded(25.5,26.5,2.4,panel);
            }
            at(c3_at+[0,1.2],0) hull(){
                rounded(25,33,3,1);
                translate([0,0,5]) rounded(23.8,31,2.2,panel);
            }
            at(voice,horn_mount-.1) difference(){cylinder(r=11.4,h=2);cylinder(r=9.1,h=2.1);}
            at(on_board(mic),0) cylinder(d1=23,d2=21,h=2.1+panel);
        }
        at(amp_at,-eps) rounded(22.8,23.8,1.4,amp_clear_z+eps);
        at(c3_at+[0,1.2],-eps) rounded(20.8,28.5,1.1,5+eps);
        at(speaker_at,-eps) {
            w=speaker.x+2*speaker_gap; h=speaker.y+2*speaker_gap;
            // Clear the complete insertion path, including the underside of
            // the neighbouring key dish, not only the part above the flat lid.
            translate([0,0,-4]) rounded(w,h,1,4+seat+2*eps);
            hull(){translate([0,0,-4]) rounded(w+1.6,h+1.6,1.4,eps); translate([0,0,1.2]) rounded(w,h,1,eps);}
        }
        speaker_plenum();
        at(voice,horn_mount-eps) cylinder(d=17,h=2.4);
        at(voice,horn_mount) cylinder(d=18.2,h=3.1);
        at(voice,horn_mount-eps) rotate([0,0,horn_yaw])
            translate([-1.5,8,0]) cube([3,2.65,3]);
        dished_key(true);
        at(on_board(key),key_lip-2) rounded(20.8,20.8,1.8,16);
        at(on_board(mic),-eps) cylinder(d=18,h=2.1+eps);
        through(on_board(mic),0,2.1+panel+eps,3.4);
        through(on_board(boot),-eps,31,3.8);
        for(i=[0:2]) lid_insert_cut(i);
    }
}
// The circular spigot stays vertical; the bend points toward the listener (-Y).
horn_steps=78; horn_sides=192; horn_roll_steps=12;
horn_spigot=3; horn_od=17.6; horn_neck_wall=1.55;
horn_petal_wall=1.8; horn_lip_d=2.7;
function horn_ease(t)=let(u=max(0,min(1,t))) u*u*(3-2*u);
function horn_wall(t)=horn_neck_wall+(horn_petal_wall-horn_neck_wall)*horn_ease(t/.4)
                      +(horn_lip_d-horn_petal_wall)*horn_ease((t-.65)/.35);
function horn_unit(v)=v/norm(v);
// t is distance along the duct, not a Bezier parameter. Integrate its unit
// tangent (four-point Gauss quadrature); curvature relaxes as the bell widens.
horn_arc=68.5;
function horn_dir(t)=let(b=81*(t+.48*t*(1-t))) [0,-sin(b),cos(b)];
function horn_center(t)=[0,0,horn_spigot]+horn_arc*t*(
    .1739274226*(horn_dir(.0694318442*t)+horn_dir(.9305681558*t))+
    .3260725774*(horn_dir(.3300094782*t)+horn_dir(.6699905218*t)));
// Blend tangent to the socket over the first few mm, then gently increase
// the flare rate. Tips AND valleys share this growth law right from the inlet.
function horn_rise(t)=let(s=horn_arc*t, blend=2.4)
    (s-blend*(1-exp(-s/blend)))*(1+.17*t);
function horn_station(i)=i/horn_steps;
function horn_section(t)=
    let(v=horn_dir(t), base=(horn_od-horn_neck_wall)/2, f=horn_rise(t)/horn_rise(1))
    [horn_center(t),v,[0,v.z,-v.y],base+(35.5-base)*f,8.5*f,3.6*t*t];
function horn_surface(s,a)=
    let(k=(1-cos(6*a))/2, bloom=k+.32*k*(1-k), r=s[3]+s[4]*bloom)
    s[0]+[r*cos(a),0,0]+s[2]*(r*sin(a))+s[1]*(s[5]*(bloom-.5));
function horn_band(t)=
    let(s=horn_section(t), lo=horn_section(max(0,t-.0001)), hi=horn_section(min(1,t+.0001)))
    [for(j=[0:horn_sides-1]) let(a=360*j/horn_sides,p=horn_surface(s,a),
        across=horn_unit(horn_surface(s,a+.01)-horn_surface(s,a-.01)),
        n=t==0?[cos(a),sin(a),0]:horn_unit(cross(across,horn_surface(hi,a)-horn_surface(lo,a))))
        [p,n,cross(n,across)]];
// Offset both skins normal to the petal. At the lip, turn continuously from
// one skin into the other over a semicircle, leaving the entire opening empty.
function horn_ring(band,d,angle,dz=0)=
    [for(v=band) v[0]+d/2*(v[1]*cos(angle)+v[2]*sin(angle))+[0,0,dz]];
module horn(){
    bands=[for(i=[0:horn_steps]) horn_band(horn_station(i))];
    loops=concat([horn_ring(bands[0],horn_neck_wall,0,-horn_spigot)],
        [for(i=[0:horn_steps]) horn_ring(bands[i],horn_wall(horn_station(i)),0)],
        [for(i=[1:horn_roll_steps-1]) horn_ring(bands[horn_steps],horn_lip_d,180*i/horn_roll_steps)],
        [for(i=[horn_steps:-1:0]) horn_ring(bands[i],horn_wall(horn_station(i)),180)],
        [horn_ring(bands[0],horn_neck_wall,180,-horn_spigot)]);
    union(){
      polyhedron(points=[for(r=loops) each r],
        faces=[for(i=[0:len(loops)-1],j=[0:horn_sides-1])
            let(k=(i+1)%len(loops),h=(j+1)%horn_sides,
                a=i*horn_sides+j,b=i*horn_sides+h,c=k*horn_sides+h,d=k*horn_sides+j)
            each [[a,d,c],[a,c,b]]],convexity=12);
      // Root overlaps the spigot by 0.25 at centre and >=0.20 across its central 1.7.
      translate([-1.3,8.55,0]) cube([2.6,1.7,1.55]);
    }
}
module cap_envelope(){
    // Not a manufactured part: preview the user's ordinary replaceable cap.
    hull(){rounded(18.2,18.2,1.6,1);translate([0,0,cap_height-1]) rounded(13,13,1.5,1);}
}
module speaker_example(){
    color(dark) at(speaker_at,-speaker.z) rounded(speaker.x,speaker.y,2.6,speaker.z);
    color([.29,.29,.28]) at(speaker_at,-.02) rounded(24,15,6,.05);
}
module battery(slide=0){
    rotate([0,0,-90]){
        color(dark) translate([0,0,deck-pack.z-.6]) rounded(pack.x,pack.y,2,pack.z);
        color([.27,.25,.23]) translate([-slide,0,deck-pack.z-.9]) rounded(pack.x-2,pack.y-2,2,.4);
        color([.35,.34,.31]) at([pack.x*.35-slide,0],deck-pack.z-1.3) cube([4,8,1],center=true);
    }
}
module electronics(){
    color([.08,.40,.28]) difference(){
        linear_extrude(1.6) polygon(board_outline);
        for(p=board_holes) through(p,-.1,2);
    }
    for(b=[concat(c3_at,[18,23.5]),concat(amp_at,[20,21]),concat(tf_at,[18.5,18.5])]){
        color([.12,.35,.44]) at([b.x,b.y],10.1) rounded(b[2],b[3],1,1.6);
    }
    for(row=[pads_J1,pads_J2,pads_J3,pads_J4,pads_J6,pads_J7])
        at((row[0]+row[len(row)-1])/2,1.6+4.25) color(dark)
            cube([2.6+abs(row[0].x-row[len(row)-1].x),2.6+abs(row[0].y-row[len(row)-1].y),8.5],center=true);
    color([.60,.65,.66]) at(c3_at+[0,10.25],12.6) cube([9,7,3.4],center=true);
    color(pale) at(boot,12.4) cylinder(d=2.3,h=.9);
    // Indicative terminal and white plug; fit checks use the entire amp footprint at max height.
    color([.23,.38,.55]) at(amp_at+[-5,4.6],11.7) rounded(7,9,1,7.5);
    color(pale) at(amp_at+[-5,-5.4],11.7) rounded(6,7,1,6.2);
    // The V474 pins project from its metal-slot side: white pin labels face up.
    color([.65,.65,.62]) at(tf_at+[4.5,0],9.2) cube([16,14.5,1.8],center=true);
    color(pale) at(tf_at+[-2,0],11.72) linear_extrude(.12) text("V474",size=1.6);
    color([.18,.31,.35]) at(mic,10.1) cylinder(d=16,h=1.6);
    color(brass) at(mic,11.7) cylinder(d=4,h=1.2);
    color(dark) at(key,1.6) rounded(15.6,15.6,1,11.5);
    color(dark) at(pcb_U2,2.65) cube([3,3,2.1],center=true);
    color([.65,.68,.68]) at([0,usb_face-3.675],3.25) difference(){
        cube([8.94,7.35,3.3],center=true);
        translate([0,2,0]) cube([8.3,5,2.5],center=true);
    }
    for(p=[pcb_L1,pcb_L2]) color([.38,.39,.39]) at(p,3.1) cube([5.5,5.5,3],center=true);
    color([.22,.25,.26]) at(pcb_C1+[1.25,0],1.6) cylinder(d=6.3,h=11.2);

    // Two top screw heads; bare leads enter from +Y, never through the PCB.
    color([.12,.45,.24]) at(pcb_J10+[-2.54,-.3],1.6) difference(){
        rounded(10.16,9.8,.3,13.8);
        for(x=[-2.54,2.54]){
            translate([x,0,12.4]) cylinder(d=3.5,h=1.5);
            translate([x,5,4.7]) rotate([90,0,0]) cylinder(d=3,h=4);
        }
    }
    for(dx=[0,-5.08]) color([.66,.68,.67]) at(pcb_J10+[dx,-.3],14.1) difference(){
        cylinder(d=3,h=.65); translate([-2,-.25,.25]) cube([4,.5,.5]);
    }
}
module harness(){
    for(i=[0:1]) {
        x=-20-5.08*i;
        pts=[[-21,-31.25,deck-3],[-22.4-i*1.5,-32.1,deck-3],[-25.4-i*.9,-29,deck-3],[-32-i,-17,deck-2.8],
             [-28.6-i*1.4,-8,deck-2.4],[-29.6-i*1.4,-1,deck-2], // round the inboard side of L3's guard
             [wire_slot.x,wire_slot.y+i*2,deck-1.6],
             [wire_slot.x,wire_slot.y+i*2,pcb_z+6.3],[-34.8-i*.8,14+i,pcb_z+6.3],
             [-28.8-i,27+i,pcb_z+6.3],concat(on_board([x,24.5+i*.8]),[pcb_z+6.3]),
             concat(on_board([x,17.3]),[pcb_z+6.3])];
        color(i?dark:[.8,.12,.08]) for(j=[1:len(pts)-1]) hull(){
            translate(pts[j-1]) sphere(d=1.4,$fn=14);
            translate(pts[j]) sphere(d=1.4,$fn=14);
        }
    }
}
module shown_body(){if(preview_meshes) import("body.stl",convexity=12); else body();}
module shown_lid(){if(preview_meshes) translate([0,0,-lid_print_z]) import("lid.stl",convexity=12); else face();}
module shown_horn(){if(preview_meshes) import("horn.stl",convexity=16); else horn();}
module assembly(gap=0){
    translate([0,0,-gap*.45]) battery();
    color(green) shown_body();
    board_pose(pcb_z+gap) electronics();
    if(gap==0) harness();
    color([.29,.40,.34]) at(on_board(key),pcb_top+key_stem-cap_engagement+gap) cap_envelope();
    translate([0,0,rim+seat+gap*1.65]) speaker_example();
    color(pale) translate([0,0,rim+gap*2]) shown_lid();
    color(brass) at(voice,rim+horn_mount+gap*2.8) rotate([0,0,horn_yaw]) shown_horn();
}
module sound_half(){intersection(){children(); translate([-90,-80,-10]) cube([voice.x+90,160,210]);}}
module usb_example(){
    port_frame() translate([0,board_shift+usb_face,usb_z]){
        color([.72,.75,.73]) translate([0,-3.1,0]) cube([8.3,6.6,2.5],center=true);
        color(dark) translate([0,7.7,0]) cube([13,15,7],center=true);
        color(dark) translate([0,36,0]) rotate([90,0,0]) cylinder(d=5,h=22);
    }
}
// Assembly guide overlay only; H numbers match the board, L numbers identify cover screws.
module guide_marks(points,top,prefix,col){
    for(i=[0:len(points)-1]){
        p=points[i];
        at(p,top+.04) color(col) render() difference(){cylinder(d=8.5,h=.35);translate([0,0,-eps]) cylinder(d=4.8,h=.5);}
        at(p*(prefix=="H"?.69:.76),top+.5){
            color([.96,.91,.79]) rounded(7.3,4.8,1,.28);
            translate([0,0,.29]) color(dark) linear_extrude(.25)
                text(str(prefix,i+1),size=3.1,halign="center",valign="center",font="Liberation Sans:style=Bold");
        }
    }
}
if(part=="body") shown_body();
else if(part=="lid" && preview_meshes) import("lid.stl",convexity=12);
else if(part=="lid") intersection(){
    translate([0,0,lid_print_z]) face();
    // Clip sub-micron CGAL transform roundoff at the three coplanar post ends.
    translate([-body_r-2,-body_r-2,0]) cube([2*body_r+4,2*body_r+4,2*rim]);
}
else if(part=="horn") shown_horn();
else if(part=="exploded") assembly(27);
else if(part=="rear") rotate([180,0,0]) assembly();
else if(part=="wiring") {
    // Cut away just the rear wall in this view to reveal the terminal and feedthrough.
    color(pale) difference(){shown_body();translate([-50,24,deck+2.41]) cube([100,30,50]);}
    battery();board_pose(pcb_z) electronics();harness();
}
else if(part=="soundpath") {
    // Bisect along the curved duct centreline. These cuts are preview-only.
    color(pale) sound_half() translate([0,0,rim]) shown_lid();
    color(brass) sound_half() at(voice,rim+horn_mount) rotate([0,0,horn_yaw]) shown_horn();
    sound_half() translate([0,0,rim+seat]) speaker_example();
}
else if(part=="assembly") assembly();
else if(part=="battery-service"){color(green) shown_body(); battery(64);}
else if(part=="key-service"){
    // Both halves share the same cover height and view; left released, right bottomed.
    for(i=[0:1]) translate([28*i,0,0]) {
        color(pale) intersection(){
            translate([-on_board(key).x,-on_board(key).y,rim]) shown_lid();
            translate([-12,-2,rim-4]) cube([24,14,15]);
        }
        color(dark) translate([0,0,pcb_top]) rounded(15.6,15.6,1,11.1);
        color(brass) translate([0,0,pcb_top+key_stem-cap_engagement-key_travel*i]) cap_envelope();
    }
}
else if(part=="usb-service"){
    color(green) shown_body(); board_pose(pcb_z) electronics();
    color(pale) translate([0,0,rim]) usb_bezel();
    usb_example();
}
else if(part=="screw-map"){
    for(i=[0:1]) translate([(i-.5)*(2*body_r+10),0,0]){
        if(i==0){
            color(pale) render() shown_body();
            guide_marks(holes,pcb_z,"H",[0,.30,.24]);
        }else{
            rotate([180,0,0]) {color(pale) render() shown_body(); battery();}
            guide_marks([for(p=fasteners) [p.x,-p.y]],0,"L",[.66,.20,.02]);
        }
        at([0,body_r+15],0) color(dark) linear_extrude(.35)
            text(i?"LID: FROM BELOW":"PCB: FROM ABOVE",size=4,halign="center",font="Liberation Sans:style=Bold");
    }
}
else assert(false,"unknown part");
