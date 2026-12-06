// Millimetres. Assembly coordinates: +Z up, -Y front, +Y toward USB.
include <carrier-interface.scad>
part="assembly"; // assembly | exploded | rear | wiring | soundpath | body | lid | horn
preview_meshes=false; // export.py uses the finished solids for the illustrated guide
$fn=96;
eps=0.03;
pack=[62.5,47,16.5]; // seller nominal; allow for moulding and tape
body_r=41.7;
wall=2.2;
deck=pack.z+3; // underside of the electronics bay, top of the battery recess
pcb_z=deck+9.8;
rim=pcb_z+18.3;
panel=2.4;
joint_z=pcb_z+1.6+15.6-panel;
joint=joint_z-rim;
skirt_drop=7.6;
skirt_wall=1.20;
skirt_gap=.30;
case_inset=skirt_wall+skirt_gap;
case_r=body_r-case_inset;
case_wall=1.55;
key_chord=40.0;
key_chord_angle=270;
panel_base=pcb_z+1.6+17.4-rim;
panel_top=panel_base+panel;
board_shift=0;
pcb_offset=[0,board_shift];
function on_board(p)=p+pcb_offset;
module board_pose(z){at(pcb_offset,z) children();}
board_holes=[pcb_H1,pcb_H2,pcb_H3];
holes=[for(p=board_holes) on_board(p)];
key=pcb_SW1;
mic=(pads_J6[1]+pads_J7[1])/2;
c3_at=pads_J1[0]+[7.62,-10.16];
tf_row=(pads_J4[0]+pads_J4[5])/2;
tf_at=tf_row+[0,tf_center_from_row];
speaker_at=[0,22];
voice=[2.5,23.5];
horn_yaw=0;
horn_scale=.86;
horn_key_drop=.30; // Recess the key floor below the circular seating shoulder.
speaker=[30,20,7]; // H2030Y07: thickness 7 +/-0.2
speaker_gap=.8;  // each side of the rigid speaker frame
pcb_top=pcb_z+1.6;
amp_row=(pads_J3[0]+pads_J3[6])/2;
amp_at=amp_row+[-7.5,0];
// Seller photo: seven 2.54 mm pads calibrate the white socket, not its height.
amp_port=amp_row+[-13.55,.05];
amp_port_roof=pcb_top+28.2-rim; // local acceptance envelope; confirm with the mated plug
seat=panel_top-1.0;
horn_mount=seat+1.95;
collar_top=horn_mount+3.9;
key_lip=pcb_top+15.6-rim;
cap_height=10; // replaceable commercial 1u cap envelope, preview only
cap_engagement=3;
key_stem=15.1;
key_travel=4.3;
// Three PCB screws plus two side lid screws, all M2.5 × 8.
fasteners=[[35.1,-5.1],[-35.1,-5.1]];
battery_offset=.8;
battery_tail=battery_offset+pack.x/2;
battery_wire_x=-12.5;
battery_wire_y=battery_tail+2.1;
battery_switch_x=12;
battery_switch_y=battery_tail-6;
lid_indices=[0:len(fasteners)-1];
lid_head_depth=2.6;
lid_head_z=deck+lid_head_depth;
lid_flange_z=lid_head_z+2.4;
lid_mouth_z=lid_flange_z+.4;
lid_print_z=rim-lid_mouth_z; // two coplanar post ends on the bed
lid_boss_r=3.65; lid_boss_slip=.35;
lid_head_d=6.8; lid_screw_len=8;
// Minibox f2a5e5e: cap through-hole, cylindrical glued nut, then narrower tip relief.
screw_hole_d=3.0; insert_d=4.7; insert_depth=5.2; tip_d=2.8;
tip_depth=7; // for the local 8 mm screws, not Minibox's 10 mm shell screws
post_inner_x=31.7;
assert(min([for(p=fasteners) min(case_r-1-lid_boss_slip-norm(p),abs(p.x)-post_inner_x)-2.35])>=.84,
    "L insert sidewall");
lid_engagement=lid_screw_len-(lid_mouth_z-lid_head_z);
assert(lid_engagement>=5 && lid_engagement<tip_depth-1.5,"L screw reach / tip clearance");
green=[.07,.30,.27]; pale=[.86,.77,.60]; brass=[.82,.54,.21]; dark=[.16,.14,.13];
module at(p,z){translate([p.x,p.y,z]) children();}
module rounded(w,h,r,z) {
    linear_extrude(z) offset(r=r) square([w-2*r,h-2*r],center=true);
}
module through(p,z,h,d=screw_hole_d){at(p,z) cylinder(d=d,h=h);}
module upper_outline(inset=0){
    offset(r=2) offset(delta=-2) intersection(){
        circle(r=body_r-inset);
        rotate(key_chord_angle)
            translate([-body_r-1,-body_r-1]) square([body_r+1+key_chord-inset,2*body_r+2]);
    }
}
module upper_slice(z,inset=0,h=eps){
    translate([0,0,z]) linear_extrude(h) upper_outline(inset);
}
module lid_bearing_land(p){
    // Add bearing thickness on the inside, never a projecting sleeve beneath the divider.
    // Overlap the relief cutter in XY and Z without moving its bearing plane.
    at(p+[sign(p.x)*2.7,0],deck+2.4-eps)
        rounded(13.6,10,1.4,lid_head_depth+2*eps);
}
module boss_envelope(extra=0){
    cylinder(r=case_r-1-lid_boss_slip+extra,h=rim+panel_base+eps);
}
module post_profile(i,extra=0){
    intersection(){
        boss_envelope(extra);
        at(fasteners[i],lid_mouth_z) cylinder(r=lid_boss_r+extra,h=rim+panel_base-lid_mouth_z+eps);
    }
}
module lid_body_cut(i){
    p=fasteners[i];
    through(p,-eps,lid_head_z+eps,lid_head_d);
    // Open the lower edge where the curved foot would otherwise leave a
    // paper-thin skin in front of the straight tool path.
    rotate(atan2(p.y,p.x)) hull(){
        translate([norm(p),0,-eps]) rounded(16,lid_head_d,1.4,eps);
        translate([norm(p),0,deck-3]) cylinder(d=lid_head_d,h=eps);
    }
    through(p,lid_head_z-eps,lid_flange_z-lid_head_z+2*eps);
    intersection(){
        boss_envelope(lid_boss_slip);
        at(p,lid_flange_z) cylinder(r=lid_boss_r+lid_boss_slip,h=rim-lid_flange_z);
    }
}
module lid_insert(i){
    translate([0,0,-rim]) difference(){
        post_profile(i);
        translate([-post_inner_x,-body_r,0]) cube([2*post_inner_x,2*body_r,2*rim]);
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
function foot_r(z)=case_r-1.7*(1-sin(90*min(z/13,1)));
module pack_sweep(h,extra=0){
    translate([0,battery_offset,0]) rounded(48.6+2*extra,64.1+2*extra,2+extra,h);
}
module foot_profile(z,inset){
    translate([0,0,z]) linear_extrude(eps) offset(delta=-inset) hull(){
        circle(r=foot_r(z));
        translate([0,battery_offset]) offset(r=3.35) square([44.6,60.1],center=true);
    }
}
module pot_loft(inset=0){
    for(i=[0:9]) hull(){
        foot_profile(i*1.3-inset*.02,inset);
        foot_profile((i+1)*1.3,inset);
    }
    translate([0,0,13]) cylinder(r=case_r-inset,h=deck+.15-13);
}
module pot_foot(){
    difference(){
        pot_loft();
        difference(){
            pot_loft(2.2);
            // Do not hollow behind the clipped front skin: keep a full ligament.
            translate([-body_r,-2*body_r,-1])
                cube([2*body_r,2*body_r-key_chord+case_inset+1.6,deck+2]);
        }
        // Keep the rectangular tolerance envelope at the front corners, even
        // where the curved profile blends into the cylindrical upper deck.
        translate([0,0,-eps]) pack_sweep(deck+eps);
        // Full-width, straight rear cover exit; no sill at tabletop level.
        translate([-(pack.y+3.4)/2,0,-eps]) cube([pack.y+3.4,body_r+2,deck+eps]);
    }
}
usb_feed=[-29,15];
module battery_switch_access(){
    // Open the divider over the slider and bring the finger path out through the tail wall.
    access_y=battery_switch_y-8;
    at([battery_switch_x,(access_y+47)/2],deck-.12) rounded(20,47-access_y,2,9.62);
    hull(){
        at([battery_switch_x,40],29-eps) rounded(20,14,2,eps);
        at([battery_switch_x,40],33-eps) rounded(12,14,2,eps);
    }
}
module body(){
    intersection(){
        upper_slice(0,case_inset,joint_z+eps);
        body_solid();
    }
}
module body_solid() {
    difference(){
        union(){
            difference(){
                upper_slice(deck,case_inset,joint_z-deck);
                upper_slice(deck+2.4,case_inset+case_wall,joint_z-deck-2.4+eps);
            }
            pot_foot();
            for(p=holes) pillar(p,pcb_z,deck+2.39);
            for(p=fasteners) lid_bearing_land(p);
        }
        at([battery_wire_x,battery_wire_y],deck-.1) rounded(7,4,1,3);
        battery_switch_access();
        at(usb_feed,deck-.1) rounded(6.5,12,1,3);
        // Pass the slim plug sideways through the lower wall, above the tabletop.
        translate([-44,usb_feed.y,5.25]) rotate([0,90,0]) rounded(6,12,1,18);
        for(i=lid_indices) lid_body_cut(i);
    }
}
module key_tray(z,h,border=0){
    at(on_board(key)+[0,-12.75],z) rounded(22.8+2*border,48.5+2*border,3+border,h);
}
module cover_shell(){
    difference(){
        union(){
            upper_slice(joint,0,panel_top-joint-.45+eps);
            hull(){
                upper_slice(panel_top-.45,0);
                upper_slice(panel_top-eps,.45);
            }
        }
        difference(){
            upper_slice(joint-eps,wall,panel_base-joint+eps);
            key_tray(joint-2*eps,panel_base-joint+3*eps,.45);
        }
    }
}
module cover_skirt(){
    bottom=joint-skirt_drop;
    lead=.15;
    difference(){
        union(){
            upper_slice(bottom+lead,0,skirt_drop-lead+eps);
            hull(){
                upper_slice(bottom,lead);
                upper_slice(bottom+lead);
            }
        }
        upper_slice(bottom-eps,skirt_wall,skirt_drop+3*eps);
        hull(){
            upper_slice(bottom-eps,skirt_wall-.12);
            upper_slice(bottom+.60,skirt_wall);
        }
    }
}
module speaker_plenum(){
    hull(){
        at(speaker_at,seat-eps) rounded(27,17,2,eps);
        at(voice,horn_mount-.35) cylinder(r=8.5*horn_scale,h=2*eps);
    }
    at(voice,horn_mount-.35) cylinder(r=8.5*horn_scale,h=.35+eps);
}
module face(){
    difference(){
        union(){
            cover_shell();
            cover_skirt();
            // The ring seats on the smaller body without filling the outer slip gap.
            difference(){
                upper_slice(joint,case_inset,1.05);
                upper_slice(joint-eps,case_inset+case_wall,1.05+2*eps);
            }
            for(i=lid_indices) lid_insert(i);
            at(speaker_at,seat-1.6) rounded(34.4,24.4,2,1.6+eps);
            at(voice,panel_top-eps) cylinder(r=12.3,h=collar_top-panel_top+eps);
            // The wide end of the plenum must stay under solid stock where it crosses the deck.
            hull(){
                at(speaker_at,panel_top-eps) rounded(35,25,2.8,eps);
                at(voice,horn_mount+.35-eps) cylinder(r=13,h=eps);
            }
            at(amp_port,panel_top-eps)
                rounded(14,16,2.7,amp_port_roof+panel-panel_top+eps);
        }
        at(amp_port,panel_base-eps) rounded(10,12.2,.7,amp_port_roof-panel_base+eps);
        at(speaker_at,seat-1.6-eps)
            rounded(speaker.x+2*speaker_gap,speaker.y+2*speaker_gap,1,1.6+2*eps);
        // Front-right speaker lead exit; stop below the sealing shoulder.
        at([13.6,10.5],panel_base-.65) rounded(4,4,.6,1.05);
        speaker_plenum();
        // Clear the relocated amp corner without opening the lowered key tray.
        at(amp_at+[-8.7,-8.1],pcb_top-rim-eps) rounded(3.4,4,.5,13.9+eps);
        socket_d=horn_od*horn_scale+.6;
        at(voice,horn_mount-eps) cylinder(d=17*horn_scale,h=2.4*horn_scale);
        at(voice,horn_mount) cylinder(d=socket_d,h=horn_spigot*horn_scale+.1);
        // The socket stays at the low shoulder; the chamfer above it surrounds the horn neck.
        flare_z=horn_mount+(horn_spigot-.05)*horn_scale;
        at(voice,flare_z) cylinder(d1=socket_d,d2=25*horn_scale,h=collar_top-flare_z+eps);
        at(voice,horn_mount-horn_key_drop) rotate([0,0,horn_yaw])
            translate([-1.3*horn_scale-.2,8*horn_scale,0])
                cube([2.6*horn_scale+.4,2.25*horn_scale+.4,collar_top-horn_mount+horn_key_drop+eps]);
        key_tray(key_lip,panel_top-key_lip+eps);
        at(on_board(key),key_lip-panel-eps) rounded(20.8,20.8,1.8,16);
        through(on_board(mic),panel_base-eps,panel+2*eps,3.4);
        for(i=lid_indices) lid_insert_cut(i);
    }
}
// The circular spigot stays vertical; the bend points toward the listener (-Y).
horn_steps=78; horn_sides=192; horn_roll_steps=12;
horn_spigot=3; horn_od=17.6; horn_neck_wall=1.55;
horn_petal_wall=1.8; horn_lip_d=2.7;
horn_open_angle=75;
horn_phase=30;
horn_valley=36.7;
horn_wave=3.0;
horn_lead=2.2;
function horn_ease(t)=let(u=max(0,min(1,t))) u*u*(3-2*u);
function horn_wall(t)=horn_neck_wall+(horn_petal_wall-horn_neck_wall)*horn_ease(t/.4)
                      +(horn_lip_d-horn_petal_wall)*horn_ease((t-.65)/.35);
function horn_unit(v)=v/norm(v);
// t is distance along the duct, not a Bezier parameter. Integrate its unit
// tangent (four-point Gauss quadrature); curvature relaxes as the bell widens.
horn_arc=68.5;
function horn_dir(t)=let(b=horn_open_angle*(t+.48*t*(1-t))) [0,-sin(b),cos(b)];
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
    [horn_center(t),v,[0,v.z,-v.y],base+(horn_valley-base)*f,horn_wave*f,horn_lead*t*t];
function horn_surface(s,a)=
    let(k=(1-cos(6*(a-horn_phase)))/2, bloom=k+.32*k*(1-k), r=s[3]+s[4]*bloom)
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
module bow_ear(){
    hull(){
        translate([10.7,-1.05,9.8]) scale([1.5,2.5,1.75]) sphere(1,$fn=40);
        translate([15,-1.25,14.1]) scale([3.0,3.8,4.6]) sphere(1,$fn=48);
        translate([25.2,-2.3,16.3]) rotate([0,-15,0])
            scale([11.5,5.2,9.4]) sphere(1,$fn=64);
        translate([32.3,-3.1,19.2]) scale([5.4,4.4,6.6]) sphere(1,$fn=64);
    }
}
module horn(){
    bands=[for(i=[0:horn_steps]) horn_band(horn_station(i))];
    loops=concat([horn_ring(bands[0],horn_neck_wall,0,-horn_spigot)],
        [for(i=[0:horn_steps]) horn_ring(bands[i],horn_wall(horn_station(i)),0)],
        [for(i=[1:horn_roll_steps-1]) horn_ring(bands[horn_steps],horn_lip_d,180*i/horn_roll_steps)],
        [for(i=[horn_steps:-1:0]) horn_ring(bands[i],horn_wall(horn_station(i)),180)],
        [horn_ring(bands[0],horn_neck_wall,180,-horn_spigot)]);
    scale([horn_scale,horn_scale,horn_scale]) union(){
      polyhedron(points=[for(r=loops) each r],
        faces=[for(i=[0:len(loops)-1],j=[0:horn_sides-1])
            let(k=(i+1)%len(loops),h=(j+1)%horn_sides,
                a=i*horn_sides+j,b=i*horn_sides+h,c=k*horn_sides+h,d=k*horn_sides+j)
            each [[a,d,c],[a,c,b]]],convexity=12);
      // Root overlaps the spigot by 0.25 at centre and >=0.20 across its central 1.7.
      translate([-1.3,8.55,0]) cube([2.6,1.7,1.55]);
      bow_ear();
      mirror([1,0,0]) bow_ear();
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
    translate([0,battery_offset,0]) rotate([0,0,-90]){
        color(dark) translate([0,0,deck-pack.z-.6]) rounded(pack.x,pack.y,2,pack.z);
        color([.27,.25,.23]) translate([-slide,0,deck-pack.z-.9]) rounded(pack.x-2,pack.y-2,2,.4);
        color([.35,.34,.31]) at([pack.x*.35-slide,0],deck-pack.z-1.3) cube([4,8,1],center=true);
    }
    color([.31,.31,.31]) at([battery_switch_x,battery_switch_y],deck-.6) rounded(6.5,3.2,.6,1.1);
    for(i=[0:1]){
        x=battery_wire_x+(i-.5)*1.5;
        points=[[x,battery_tail-.15,deck-1.5],[x,battery_wire_y,deck-1.5],
                [x,battery_wire_y,deck+.1],[x,battery_wire_y,deck+4]];
        color(i?dark:[.8,.12,.08]) for(j=[1:len(points)-1]) hull(){
            translate(points[j-1]) sphere(d=1.3,$fn=14);
            translate(points[j]) sphere(d=1.3,$fn=14);
        }
    }
}
module electronics(){
    color([.08,.40,.28]) difference(){
        linear_extrude(1.6) polygon(board_outline);
        for(p=board_holes) through(p,-.1,2);
    }
    for(b=[concat(c3_at,[18,23.5]),concat(amp_at,[20,18.5])]){
        color([.12,.35,.44]) at([b.x,b.y],10.1) rounded(b[2],b[3],1,1.6);
    }
    for(row=[pads_J1,pads_J2,pads_J3,pads_J6,pads_J7])
        at((row[0]+row[len(row)-1])/2,1.6+4.25) color(dark)
            cube([2.6+abs(row[0].x-row[len(row)-1].x),2.6+abs(row[0].y-row[len(row)-1].y),8.5],center=true);
    color([.60,.65,.66]) at(c3_at+[0,9.25],11.7) rounded(9,8,.65,3.4);
    for(x=[-5.2,5.2]) color(pale) at(c3_at+[x,1.3],11.7) rounded(4,5,.65,2.4);
    color([.67,.24,.21]) at(c3_at+[0,-10.65],11.7) rounded(7,1.9,.2,1.8);
    color(pale) at(amp_port,11.7) rounded(5.5,6.6,.6,6.2);
    color(dark) at(tf_row,1.6+2.5) cube([15.24,2.54,5],center=true);
    color(dark) at(tf_row+[0,-1.27],1.6+5+1.27) cube([15.24,5.08,2.54],center=true);
    color(brass) for(p=pads_J4) at(p+[0,-2.54],1.6+2.9)
        cube([.64,.64,4.2],center=true);
    color([.10,.28,.55]) at(tf_at,1.6+5+2.54) rounded(18,27.5,.6,1.6);
    color([.65,.65,.62]) at(tf_at+[0,6.25],1.6+5+2.54-1.8) rounded(13,15,.4,1.8);
    color([.18,.31,.35]) at(mic,10.1) difference(){
        cylinder(d=14,h=1);
        cylinder(d=1.3,h=1.1);
    }
    for(p=concat(pads_J6,pads_J7))
        color([.65,.67,.67]) at(p,11.1) cylinder(d1=1.6,d2=.5,h=2.5);
    color(dark) at(key,1.6) rounded(15.6,15.6,1,11.5);
    // The short terminal's row is horizontal; wire entries face the front.
    at(pcb_J10,1.6) translate([1.75,0,0]){
        color([.12,.45,.24]) difference(){
            rounded(7,6.9,.3,8.8);
            for(x=[-1.75,1.75]){
                translate([x,0,7.4]) cylinder(d=2.6,h=1.5);
                translate([x,-3.6,3.7]) rotate([-90,0,0]) cylinder(d=2.6,h=4);
            }
        }
        for(x=[-1.75,1.75]) color([.66,.68,.67]) translate([x,0,7.5]) difference(){
            cylinder(d=2.5,h=.6);
            translate([-1.4,-.2,.25]) cube([2.8,.4,.5]);
        }
    }
}
module harness(){
    for(i=[0:1]) {
        terminal_x=pcb_J10.x+3.5*i;
        // Only the external module's regulated output to J10 is shown.
        pts=[[19-i,24+i,pcb_z+3],[27+i,13+i,pcb_z+3],[32+i,-2,pcb_z+4],
             [25+i,-24,pcb_z+4],[11,-31-i,pcb_z+4],[-5,-32-i,pcb_z+5.3],
             [terminal_x,-31,pcb_z+5.3],[terminal_x,pcb_J10.y-3.45,pcb_z+5.3]];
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
    // Schematic cable preview only; mated plug and bend radius require trial fit.
    pts=[[c3_at.x,c3_at.y+13,45.55],[c3_at.x,18,45.55],[-26,21,41],
         [-29,18,32],[-29,15,23],[-29,15,13],[-29,15,8],[-33,15,5.25],[-50,15,5.25]];
    color(dark) for(i=[1:len(pts)-1]) hull(){
        translate(pts[i-1]) sphere(d=2.5,$fn=20);
        translate(pts[i]) sphere(d=2.5,$fn=20);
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
                text(str(prefix,i+(prefix=="L"?2:1)),size=3.1,halign="center",valign="center",font="Liberation Sans:style=Bold");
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
    color(green) difference(){
        shown_body();
        translate([-50,15,-eps]) cube([50,35,rim+eps]);
    }
    battery(); board_pose(pcb_z) electronics();
    usb_example();
}
else if(part=="screw-map"){
    for(i=[0:1]) translate([(i-.5)*(2*body_r+10),0,0]){
        if(i==0){
            color(pale) render() shown_body();
            guide_marks(holes,pcb_z,"H",[0,.30,.24]);
        }else{
            rotate([180,0,0]) {color(pale) render() shown_body(); battery();}
            guide_marks([for(p=fasteners) [p.x,-p.y]],-deck,"L",[.66,.20,.02]);
        }
        at([0,body_r+15],0) color(dark) linear_extrude(.35)
            text(i?"LID: FROM BELOW":"PCB: FROM ABOVE",size=4,halign="center",font="Liberation Sans:style=Bold");
    }
}
else assert(false,"unknown part");
