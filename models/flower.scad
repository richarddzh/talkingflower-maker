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
hood_center=[2.1,13.8];
hood_size=[40.2,42];
hood_top=amp_port_roof+panel;
seat=pcb_top+13+1.5+7.2+.5-rim;
horn_mount=seat+4.5;
key_lip=pcb_top+15.6-rim;
cap_height=10; // replaceable commercial 1u cap envelope, preview only
cap_engagement=3;
key_stem=15.1;
key_travel=4.3;
// Three PCB screws plus two side lid screws, all M2.5 × 8.
fasteners=[[35.1,-5.1],[-35.1,-5.1]];
battery_offset=.8;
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
wire_slot=[-36.6,5];
usb_z=pcb_z+1.6+1.65; // J8 centre, not the native receptacle on the C3 mezzanine
panel_face=board_shift+usb_face;
usb_slot_half=8.4;
usb_slot_floor=pcb_z-.6;
usb_cheek_top=joint_z-skirt_drop-.35;
module usb_passage(){
    // An open-top U seat lets the whole soldered carrier drop in vertically.
    translate([-usb_slot_half,body_r-5,usb_slot_floor])
        cube([2*usb_slot_half,9,rim-pcb_z+1]);
}
module body(){
    difference(){
        union(){
            intersection(){
                upper_slice(0,case_inset,joint_z+eps);
                body_solid();
            }
            usb_landing();
        }
        usb_passage();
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
        // Battery wire feeds through the deck beside the glued box.
        at(wire_slot,deck-.1) rounded(4,8,1.6,3);
        at(wire_slot+[.6,7.5],deck-.1) rounded(4,2.4,1,3);
        for(i=lid_indices) lid_body_cut(i);
    }
}
module usb_landing(){
    // A wide, load-bearing surround in the body, with a planar outer datum
    // at the receptacle mouth. Both cheeks start at the solid divider.
    hull(){
        translate([0,panel_face,deck+1.6]) linear_extrude(eps)
            polygon([[-13,-6.8],[13,-6.8],[13,-2.0],[-13,-2.0]]);
        translate([0,panel_face,usb_slot_floor-2.0]) linear_extrude(usb_cheek_top-usb_slot_floor+2.0)
            polygon([[-14,-5],[14,-5],[14,-2.1],[12.2,0],[-12.2,0],[-14,-2.1]]);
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
        at(voice,horn_mount-eps) cylinder(r=8.5*horn_scale,h=2*eps);
    }
}
module shared_hood(){
    bevel=.65;
    at(hood_center,panel_top-eps) rounded(hood_size.x,hood_size.y,3.5,hood_top-panel_top-bevel+2*eps);
    hull(){
        at(hood_center,hood_top-bevel) rounded(hood_size.x,hood_size.y,3.5,eps);
        at(hood_center,hood_top-eps) rounded(hood_size.x-2*bevel,hood_size.y-2*bevel,3.5-bevel,eps);
    }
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
            shared_hood();
            at(speaker_at,seat-3) rounded(34.4,24.4,2,3+eps);
        }
        at(amp_port,-eps) rounded(10.2,12.6,1.4,amp_port_roof+eps);
        at(speaker_at,-eps) {
            w=speaker.x+2*speaker_gap; h=speaker.y+2*speaker_gap;
            // Clear the complete insertion path, including the underside of
            // the neighbouring key dish, not only the part above the flat lid.
            translate([0,0,-4]) rounded(w,h,1,4+seat+2*eps);
            hull(){translate([0,0,-4]) rounded(w+1.6,h+1.6,1.4,eps); translate([0,0,1.2]) rounded(w,h,1,eps);}
        }
        speaker_plenum();
        socket_d=horn_od*horn_scale+.6;
        at(voice,horn_mount-eps) cylinder(d=17*horn_scale,h=2.4*horn_scale);
        at(voice,horn_mount) cylinder(d=socket_d,h=horn_spigot*horn_scale+.1);
        // The socket stays at the low shoulder; the chamfer above it surrounds the horn neck.
        flare_z=horn_mount+(horn_spigot-.05)*horn_scale;
        at(voice,flare_z) cylinder(d1=socket_d,d2=25*horn_scale,h=hood_top-flare_z+eps);
        at(voice,horn_mount-horn_key_drop) rotate([0,0,horn_yaw])
            translate([-1.3*horn_scale-.2,8*horn_scale,0])
                // Open the keyway all the way up; the flare hides it at the hood surface.
                cube([2.6*horn_scale+.4,2.25*horn_scale+.4,hood_top-horn_mount+horn_key_drop+eps]);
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
        translate([10.7,-1.05,9.8]) scale([1.5,2.5,1.75]) sphere(1,$fn=32);
        translate([14,-1,13.2]) scale([2.35,3.0,4.0]) sphere(1,$fn=36);
        translate([23.2,-1.3,14.4]) rotate([0,-19,0])
            scale([8.1,4,7.45]) sphere(1,$fn=48);
        translate([31.4,-1.8,18]) scale([3.2,2.2,3.1]) sphere(1,$fn=40);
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
}
module electronics(){
    color([.08,.40,.28]) difference(){
        linear_extrude(1.6) polygon(board_outline);
        for(p=board_holes) through(p,-.1,2);
    }
    for(b=[concat(c3_at,[18,23.5]),concat(amp_at,[20,18.5]),concat(tf_at,[18.5,18.5])]){
        color([.12,.35,.44]) at([b.x,b.y],10.1) rounded(b[2],b[3],1,1.6);
    }
    for(row=[pads_J1,pads_J2,pads_J3,pads_J4,pads_J6,pads_J7])
        at((row[0]+row[len(row)-1])/2,1.6+4.25) color(dark)
            cube([2.6+abs(row[0].x-row[len(row)-1].x),2.6+abs(row[0].y-row[len(row)-1].y),8.5],center=true);
    color([.60,.65,.66]) at(c3_at+[0,9.25],11.7) rounded(9,8,.65,3.4);
    for(x=[-5.2,5.2]) color(pale) at(c3_at+[x,1.3],11.7) rounded(4,5,.65,2.4);
    color([.67,.24,.21]) at(c3_at+[0,-10.65],11.7) rounded(7,1.9,.2,1.8);
    color(pale) at(amp_port,11.7) rounded(5.5,6.6,.6,6.2);
    // The V474 pins project from its metal-slot side: white pin labels face up.
    color([.65,.65,.62]) at(tf_at+[4.5,0],9.2) cube([16,14.5,1.8],center=true);
    color(pale) at(tf_at+[-2,0],11.72) linear_extrude(.12) text("V474",size=1.6);
    color([.18,.31,.35]) at(mic,10.1) difference(){
        cylinder(d=14,h=1);
        cylinder(d=1.3,h=1.1);
    }
    for(p=concat(pads_J6,pads_J7))
        color([.65,.67,.67]) at(p,11.1) cylinder(d1=1.6,d2=.5,h=2.5);
    color(dark) at(key,1.6) rounded(15.6,15.6,1,11.5);
    color(dark) at(pcb_U2,2.65) cube([3,3,2.1],center=true);
    color([.65,.68,.68]) at([0,usb_face-3.675],3.25) difference(){
        cube([8.94,7.35,3.3],center=true);
        translate([0,2,0]) cube([8.3,5,2.5],center=true);
    }
    for(p=[pcb_L1,pcb_L2]) color([.38,.39,.39]) at(p,3.1) cube([5.5,5.5,3],center=true);

    // Rotation follows the PCB: the two inlets face the left-hand wire slot.
    at(pcb_J10,1.6) rotate([0,0,90]) translate([-2.84,-.5,0]){
        color([.12,.45,.24]) difference(){
            rounded(10.76,10,.3,14.07);
            for(x=[-2.24,2.84]){
                translate([x,1,12.67]) cylinder(d=3.5,h=1.5);
                translate([x,5.1,4.7]) rotate([90,0,0]) cylinder(d=3,h=4);
            }
        }
        for(x=[-2.24,2.84]) color([.66,.68,.67]) translate([x,1,12.77]) difference(){
            cylinder(d=3,h=.65);
            translate([-2,-.25,.25]) cube([4,.5,.5]);
        }
    }
}
module harness(){
    for(i=[0:1]) {
        terminal_y=pcb_J10.y-5.08*i;
        pts=[[-21,-31.25,deck-3],[-22.4-i*1.5,-32.1,deck-3],[-25.4-i*.9,-29,deck-3],[-32-i,-17,deck-2.8],
             [-28.6-i*1.4,-8,deck-2.4],[-29.6-i*1.4,-1,deck-2], // round the inboard side of L3's guard
             [wire_slot.x,wire_slot.y+i*2,deck-1.6],
             [wire_slot.x,wire_slot.y+i*2,pcb_z+6.3],[-33.8-i*.7,terminal_y-2.5,pcb_z+6.3],
             [-31.3-i*.5,terminal_y,pcb_z+6.3],[pcb_J10.x-4.45,terminal_y,pcb_z+6.3]];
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
    translate([0,panel_face,usb_z]){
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
    color(green) shown_body(); board_pose(pcb_z) electronics();
    color(pale) intersection(){
        translate([0,0,rim]) shown_lid();
        translate([-20,panel_face-6,usb_z]) cube([40,8,joint_z-usb_z+2]);
    }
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
