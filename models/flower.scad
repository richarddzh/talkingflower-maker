// Millimetres. Assembly coordinates: +Z up, -Y front, +Y toward USB.
include <carrier-interface.scad>
include <pocket.scad>
include <speaker-interface.scad>
part="assembly"; // assembly | exploded | rear | wiring | soundpath | body | lid | horn
preview_meshes=false; // export.py uses the finished solids for the illustrated guide
$fn=96;
eps=0.03;
body_r=41.7;
wall=2.2;
deck=0; // tabletop; electronics floor starts directly on the bed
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
key_chord=40.0;
key_chord_angle=270;
panel_base=pcb_z+1.6+19.9-rim;
panel_top=panel_base+panel;
board_shift=0;
pcb_offset=[0,board_shift];
function on_board(p)=p+pcb_offset;
module board_pose(z){at(pcb_offset,z) children();}
board_holes=[pcb_H1,pcb_H2,pcb_H3,pcb_H4];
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
seat=39.10-rim; // Speaker shoulder and horn interface do not follow the common lid.
horn_mount=seat+1.95;
collar_top=horn_mount+3.9;
key_lip=pcb_top+15.6-rim;
cap_height=10; // replaceable commercial 1u cap envelope, preview only
cap_engagement=3;
key_stem=15.1;
key_travel=4.3;
// H3 can be a bare support. If fitted, its screw and nut must both be nylon (antenna).
fasteners=[[35.1,-5.1],[-35.1,-5.1]];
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
        translate([-body_r-1,-body_r-1]) square([2*body_r+2,body_r+1+rear_chord-inset]);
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
module pillar(p,top,base,nylon=false,r=4.2) {
    at(p,base) difference(){
        cylinder(r=r,h=top-base);
        translate([0,0,top-base]) rotate([180,0,0]) {
            if(nylon) translate([0,0,-eps]) {
                cylinder(d=5.3/cos(30),h=2.3+eps,$fn=6);
                cylinder(d=tip_d,h=tip_depth+eps);
            } else nut_socket();
        }
    }
}
pocket_z=shared_cavity[1].z;
pocket_mid=[for(k=[0:1]) (shared_cavity[0][k]+shared_cavity[1][k])/2];
lip_r=.7; foot_r=.8; bridge_r=1.2; cove_r=1.6; mouth_r=.45;
// Pairs of axial level and offset trace a circular quadrant (six facets).
function low_edge(r,z=0,n=6)=[for(i=[0:n]) let(a=90*i/n) [z+r*(1-cos(a)),r*(1-sin(a))]];
function high_edge(r,z,n=6)=[for(i=[0:n]) let(a=90*i/n) [z-r+r*sin(a),r*(1-cos(a))]];
module pocket_plan(offset_by=0,inner=false){
    inner_r=2.6;
    translate(pocket_mid) offset(r=inner_r+(inner?0:case_wall)+offset_by)
        square([for(k=[0:1]) shared_cavity[1][k]-shared_cavity[0][k]-2*inner_r],center=true);
}
module bridge_plan(inset){
    hull(){
        upper_outline(case_inset+inset);
        pocket_plan(-inset);
    }
}
module slice_plan(z,offset_by,kind){
    translate([0,0,z]) linear_extrude(.001)
        if(kind=="bridge") bridge_plan(offset_by);
        else pocket_plan(offset_by,kind=="cavity");
}
module loft_plan(levels,kind){
    for(i=[1:len(levels)-1]) hull(){
        slice_plan(levels[i-1].x,levels[i-1].y,kind);
        slice_plan(levels[i].x,levels[i].y,kind);
    }
}
module pocket_stock(){
    // Both ends of the broad, tangent plinth are supported all the way to the bed.
    loft_plan(concat(low_edge(foot_r),high_edge(bridge_r,bridge_top-.001)),"bridge");
    // Curve out into the bridge instead of a right-angled pocket/plinth junction.
    // Intersect the expanded lower profile with the plinth plan on the flanks.
    // Clip the cove on the two outer flanks; keep the long outside wall flush.
    intersection(){
        linear_extrude(pocket_z) bridge_plan(0);
        loft_plan(low_edge(cove_r,bridge_top-.005),"pocket");
    }
    loft_plan(concat([[foot_r,0]],[for(q=high_edge(lip_r,pocket_z-.001)) [q.x,-q.y]]),"pocket");
}
module pocket_cavity(){
    loft_plan(concat([[shared_cavity[0].z,0]],high_edge(lip_r,pocket_z),
                     [[pocket_z+1,lip_r]]),"cavity");
}
module ring_loft(rings){
    m=len(rings); n=len(rings[0]);
    polyhedron(points=[for(r=rings) each r],faces=concat(
        [[for(j=[n-1:-1:0]) j],[for(j=[0:n-1]) (m-1)*n+j]],
        [for(i=[0:m-2],j=[0:n-1]) let(k=(j+1)%n,a=i*n+j,b=i*n+k)
            each [[a,b,b+n],[a,b+n,a+n]]]),convexity=8);
}
function grip_profile(extra)=let(s0=2.4,r=grip_radius+extra,s=s0-extra,
    a=asin(s0/(grip_radius+s0)),x=(grip_radius+s0)*cos(a),
    right=concat([for(i=[0:24]) let(v=-90+(90-a)*i/24) [r*cos(v),r*sin(v)]],
                 [for(i=[1:10]) let(v=180-a-(90-a)*i/10) [x+s*cos(v),-s0+s*sin(v)]]))
    // Extend the horizontal shoulder tangentially past the rim, so a rounded
    // slot end cannot leave a zero-area STL facet along the narrow top land.
    concat([[-x-.6,.04-extra]], [for(i=[len(right)-1:-1:1]) [-right[i].x,right[i].y]],
           right,[[x+.6,.04-extra],[x+.6,2],[-x-.6,2]]);
module grip_cut(){
    // Tangent R2.4 shoulders remove the sharp tips where a plain U would meet the lip.
    for(edge=[[shared_cavity[0].y-case_wall,case_wall],[shared_cavity[1].y,case_wall]]){
        q=concat([[-.1,lip_r]],low_edge(lip_r,0,7),high_edge(lip_r,edge.y,7),[[edge.y+.1,lip_r]]);
        ring_loft([for(s=q) [for(p=grip_profile(s.y)) [pack_center.x+p.x,edge.x+s.x,pocket_z-.01+p.y]]]);
    }
}
function unit(v)=v/norm(v);
function port_points(p,extra)=let(rr=.6, w=p[1]/2, t=p[5]/2,
    points=[[-w,p[2]],[w,p[2]],[w,p[3]],[t,p[4]],[-t,p[4]],[-w,p[3]]])
    [for(i=[0:5]) let(a=points[(i+5)%6],b=points[i],c=points[(i+1)%6],
        u=unit(a-b),v=unit(c-b),o=b+unit(u+v)*rr/sin(acos(u*v)/2),
        angle=atan2(u.x,-u.y),sweep=180-acos(u*v))
        for(j=[0:8]) o+(rr+extra)*[cos(angle+sweep*j/8),sin(angle+sweep*j/8)]+[p[0],0]];
module passage(p){
    end=shared_cavity[0].y; r=case_r-case_wall;
    ch=rear_chord-case_inset-case_wall; k=sqrt((r-2)*(r-2)-(ch-2)*(ch-2));
    function near_y(x,q)=abs(x)<=k?ch+q:abs(x)<k*(r+q)/(r-2)?
        ch-2+sqrt((2+q)*(2+q)-(abs(x)-k)*(abs(x)-k)):sqrt((r+q)*(r+q)-x*x);
    difference(){ring_loft(concat(
        [[for(v=port_points(p,mouth_r)) [v.x,1,v.y]]],
        [for(q=low_edge(mouth_r,-.05)) [for(v=port_points(p,q.y))
            [v.x,near_y(v.x,q.x),v.y]]],
        [for(q=high_edge(mouth_r,end)) [for(v=port_points(p,q.y)) [v.x,q.x,v.y]]],
        [[for(v=port_points(p,mouth_r)) [v.x,end+2.6,v.y]]]));
        upper_slice(-eps,case_inset+case_wall+1.5,bridge_top+.1);
    }
}
module under_access(p){
    y=(p[1]+p[2])/2; len=p[2]-p[1];
    hull(){
        at([p[0],y],-eps) rounded(p[3],len+.8,1.3,eps);
        at([p[0],y],p[5]+.15) rounded(p[4],len,1.1,eps);
    }
}
module underside(){
    // The widened hatch is internal to the flat footprint. Only the narrow saddle
    // near the pocket mouth is closed below; the exterior top and side skins stay solid.
    under_access(under_usb); under_access(under_wire);
    at([usb_drop.x,usb_drop.y],-eps) rounded(usb_drop[2],usb_drop[3],1.2,3);
    // Deep inverted flutes remove the solid wedge, but never a screw land or duct wall.
    intersection(){
        translate([0,0,-eps]) linear_extrude(bridge_top) difference(){
            bridge_plan(2.4); upper_outline(case_inset-1.6); pocket_plan();
            for(p=[usb_port,wire_port])
                translate([p[0]-p[1]/2-1.8,0]) square([p[1]+3.6,70]);
        }
        for(x=[-34:10.4:39]) translate([x,70,0]) rotate([90,0,0]) linear_extrude(80)
            polygon([[-4.2,-1],[4.2,-1],[4.2,11.8],[2,14],[-2,14],[-4.2,11.8]]);
    }
    // Short 5.4 mm crowns under both floors leave a continuous 1.6 mm upper skin.
    intersection(){
        translate([0,0,-.1]) linear_extrude(2) difference(){
            union(){upper_outline(case_inset+case_wall+2.6); pocket_plan(-1.6,true);}
            for(p=concat(holes,fasteners)) translate(p) circle(r=7);
        }
        for(x=[-30:10:30]) translate([x,70,0]) rotate([90,0,0]) linear_extrude(120)
            polygon([[-3.5,-1],[3.5,-1],[3.5,0],[2.7,.8],[-2.7,.8],[-3.5,0]]);
    }
}
module body(){
    difference(){
        union(){
            difference(){
                union(){
                    pocket_stock();
                    upper_slice(foot_r,case_inset,joint_z-foot_r);
                }
                upper_slice(2.4,case_inset+case_wall,joint_z-2.4+eps);
                pocket_cavity();
                grip_cut();
            }
            for(p=holes) pillar(p,pcb_z,2.39,p==on_board(pcb_H3));
            for(p=fasteners) intersection(){
                lid_bearing_land(p);
                upper_slice(0,case_inset,joint_z);
            }
        }
        passage(usb_port);
        passage(wire_port);
        underside();
        // The clipped barrel is a seat on both flanks; the removable skirt
        // closes this central slot when the TF card is not being serviced.
        at([tf_at.x,27.88],16.55) rounded(19,20,1.4,pocket_z);
        for(i=lid_indices) lid_body_cut(i);
    }
}
function arc_xy(x,y,rx,ry,a,b)=[for(i=[0:24]) let(t=a+(b-a)*i/24)
    [x+rx*cos(t),y+ry*sin(t)]];
module key_profile(through=false){
    // One outline: three circular corners and a tangent elliptical return
    // beside the amp. No separate corner keepout can leave a step in the rim.
    w=through?10.4:11.4; front=through?-10.4:-37; rear=through?10.4:10.95;
    r=through?1.8:3; rx=through?5.5:6.5; ry=through?1.2:1.9;
    polygon(concat(arc_xy(w-r,front+r,r,r,-90,0),arc_xy(w-rx,rear-ry,rx,ry,0,90),
                   arc_xy(-w+r,rear-r,r,r,90,180),arc_xy(-w+r,front+r,r,r,180,270)));
}
module key_tray(z,h,border=0){
    at(on_board(key),z) linear_extrude(h) offset(delta=border) key_profile();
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
            key_tray(joint-2*eps,panel_base-joint+3*eps,.5);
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
module pod_plan(inset){
    // Single L extrusion. One long right flank, one tangent inside return.
    r=3; ri=2.7; left=-17.8; right=20.95; rear=35.95;
    front=-7.35; shoulder=9.2; neck=8.95;
    offset(delta=-inset) polygon(concat(
        arc_xy(left+r,shoulder+r,r,r,180,270),
        arc_xy(neck-ri,shoulder-ri,ri,ri,90,0),
        arc_xy(neck+r,front+r,r,r,180,270),arc_xy(right-r,front+r,r,r,270,360),
        arc_xy(right-r,rear-r,r,r,0,90),arc_xy(left+r,rear-r,r,r,90,180)));
}
module speaker_pod(){
    radius=.85;
    translate([0,0,panel_top]) minkowski(){
        linear_extrude(amp_port_roof+panel-panel_top-radius) pod_plan(radius);
        sphere(r=radius,$fn=32);
    }
    at(voice,seat) cylinder(r=12.3,h=collar_top-seat);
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
            speaker_pod();
        }
        at(amp_port+[.05,0],panel_base-eps) rounded(9,12.2,.4,amp_port_roof-panel_base+eps);
        at(speaker_at,panel_base-eps)
            rounded(speaker.x+2*speaker_gap,speaker.y+2*speaker_gap,1,seat-panel_base+eps);
        // Open underneath for laying in the pair. Stop below the entire glue
        // shoulder: this joins only the electronics side, never the sound plenum.
        hull() for(p=[[14.6,4.2],[14,12.0]])
            at(p,panel_base-eps) cylinder(d=5.8,h=seat-1.6-panel_base+eps);
        speaker_plenum();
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
        at(on_board(key),key_lip-panel-eps) linear_extrude(16) key_profile(true);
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
    hull(){rounded(18.3,18.3,1.6,1);translate([0,0,cap_height-1]) rounded(13,13,1.5,1);}
}
module speaker_example(){
    color(dark) at(speaker_at,-speaker.z) rounded(speaker.x,speaker.y,2.6,speaker.z);
    color([.29,.29,.28]) at(speaker_at,-.02) rounded(24,15,6,.05);
}
module speaker_wires(){
    for(i=[-.55,.55]) color(i<0?[.72,.20,.14]:dark)
        for(j=[1:len(speaker_lead)-1]) hull()
            for(p=[speaker_lead[j-1],speaker_lead[j]]) translate(p+[i,0,0]) sphere(d=speaker_lead_d,$fn=16);
}
module speaker_seal(){
    color([.45,.42,.4]) at(speaker_at,-.5) difference(){
        rounded(29,19,1.6,.5);
        translate([0,0,-eps]) rounded(27.5,17.5,1.3,.5+2*eps);
    }
}
module battery(lift=0){
    at(pack_center,shared_cavity[0].z+lift){
        color(dark) rounded(pack_nominal.x,pack_nominal.y,2,pack_nominal.z);
        color([.32,.32,.31]) translate([6,pack_nominal.y/2-.2,pack_nominal.z-7])
            rounded(7,1.1,.4,3);
    }
}
module battery_leads(lift=0){
    points=lift==0?wire_path:concat([for(i=[0:5]) wire_path[i]],[[wire_port[0],wire_path[len(wire_path)-6].y,20]],
                                    [for(i=[len(wire_path)-5:len(wire_path)-1]) wire_path[i]+[0,0,lift]]);
    for(i=[-.8,.8]) color(i<0?[.8,.12,.08]:dark)
        for(j=[1:len(points)-1]) hull()
            for(p=[points[j-1],points[j]])
                translate(p+[i,0,0]) sphere(d=1.3,$fn=12);
}
module tf_example(){
    // Nominal full seating, not proof of contact depth. Only the inner row mates.
    tf_face=1.6+8.5+2.5;
    color(dark) at(tf_row,1.6+8.5/2) cube([15.24,2.54,8.5],center=true);
    color(dark) at(tf_row+[0,-1.27],tf_face-2.5/2) cube([15.24,5.08,2.5],center=true);
    for(p=pads_J4) for(dy=[0,-2.54]){
        color(brass) at(p+[0,dy],tf_face-2.5-6.5/2) cube([.64,.64,6.5],center=true);
        color([.68,.7,.69]) at(p+[0,dy],tf_face+1.6) cylinder(d1=1.6,d2=.55,h=2);
    }
    color([.10,.28,.55]) at(tf_at,tf_face) rounded(18.4,27.6,.6,1.6);
    color([.65,.65,.62]) at(tf_at+[0,6.25],tf_face-1.8) rounded(13,15,.4,1.8);
}
module board_example(){
    color([.08,.40,.28]) difference(){
        linear_extrude(1.6) polygon(board_outline);
        for(p=board_holes) through(p,-.1,2);
    }
}
module electronics(){
    board_example();
    tf_example();
    substrate=1.6+8.5+2.5;
    face_z=substrate+1.6;
    for(b=[concat(c3_at,[18,23.5]),concat(amp_at,[20,18.5])]){
        color([.12,.35,.44]) at([b.x,b.y],substrate) rounded(b[2],b[3],1,1.6);
    }
    for(row=[pads_J1,pads_J2,pads_J3,pads_J6,pads_J7]){
        at((row[0]+row[len(row)-1])/2,1.6+4.25) color(dark)
            cube([2.6+abs(row[0].x-row[len(row)-1].x),2.6+abs(row[0].y-row[len(row)-1].y),8.5],center=true);
        at((row[0]+row[len(row)-1])/2,substrate-1.25) color(dark)
            cube([2.5+abs(row[0].x-row[len(row)-1].x),2.5+abs(row[0].y-row[len(row)-1].y),2.5],center=true);
    }
    color([.60,.65,.66]) at(c3_at+[0,9.25],face_z) rounded(9,8,.65,3.4);
    for(x=[-5.2,5.2]) color(pale) at(c3_at+[x,1.3],face_z) rounded(4,5,.65,2.4);
    color([.67,.24,.21]) at(c3_at+[0,-10.65],face_z) rounded(7,1.9,.2,1.8);
    color(pale) at(amp_port,face_z) rounded(5.5,6.6,.6,6.2);
    color([.74,.72,.68]) at(amp_port,face_z+6.2) rounded(5.2,6.4,.5,7.5);
    color([.18,.31,.35]) at(mic,substrate) difference(){
        cylinder(d=14,h=1.6);
        cylinder(d=1.3,h=1.7);
    }
    for(p=concat(pads_J6,pads_J7))
        color([.65,.67,.67]) at(p,face_z) cylinder(d1=1.6,d2=.5,h=2.5);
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
    battery(gap*1.6);
    color(green) shown_body();
    board_pose(pcb_z+gap) electronics();
    if(gap==0){harness();speaker_wires();battery_leads();usb_example();}
    color([.29,.40,.34]) at(on_board(key),pcb_top+key_stem-cap_engagement+gap) cap_envelope();
    translate([0,0,rim+seat+gap*1.65]) {
        speaker_seal(); translate([0,0,-.5]) speaker_example();
    }
    color(pale) translate([0,0,rim+gap*2]) shown_lid();
    color(brass) at(voice,rim+horn_mount+gap*2.8) rotate([0,0,horn_yaw]) shown_horn();
}
module sound_half(){intersection(){children(); translate([-90,-80,-10]) cube([voice.x+90,160,210]);}}
module usb_example(){
    color([.42,.45,.48]) at(c3_at+[0,17.75],23.8) rounded(10,12,1,4.5);
    pts=concat([usb_tail[0]], [for(i=[1:len(usb_tail)-2]) each arc_station(usb_tail,i,usb_bend_radius)],
               [usb_tail[len(usb_tail)-1]]);
    color([.72,.47,.23]) for(i=[1:len(pts)-1]) hull()
        for(j=[i-1,i]) {
            t=unit(pts[min(j+1,len(pts)-1)]-pts[max(j-1,0)]);
            e=unit([1,0,0]-t*t.x); n=cross(t,e);
            multmatrix(concat([for(k=[0:2]) [e[k]*3,n[k]*.65,t[k]*.02,pts[j][k]]],[[0,0,0,1]]))
                sphere(1,$fn=16);
        }
    color([.50,.52,.52]) translate(parked_usb[0]) cube(parked_usb[1]-parked_usb[0]);
}
function arc_station(path,i,r)=let(p=path[i],u=unit(p-path[i-1]),v=unit(path[i+1]-p),
    a=acos(max(-1,min(1,u*v))),s=p-u*r*tan(a/2),n=unit(v-u*cos(a)),steps=max(1,ceil(a/5)))
    a<.001?[p]:[for(j=[0:steps]) s+r*(u*sin(a*j/steps)+n*(1-cos(a*j/steps)))];
// Assembly guide overlay only; H numbers match the board, L numbers identify cover screws.
module guide_marks(points,top,prefix,col){
    for(i=[0:len(points)-1]){
        p=points[i];
        at(p,top+.04) color(col) render() difference(){cylinder(d=8.5,h=.35);translate([0,0,-eps]) cylinder(d=4.8,h=.5);}
        at(p*(prefix=="H"?.69:.76),top+.5){
            color([.96,.91,.79]) rounded(7.3,4.8,1,.28);
            translate([0,0,.29]) color(dark) linear_extrude(.25)
                text(str(prefix,i+(prefix=="L"?2:1),prefix=="H"&&i==2?"*":""),size=3.1,halign="center",valign="center",font="Liberation Sans:style=Bold");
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
else if(part=="rear") rotate([0,0,180]) assembly();
else if(part=="wiring") {
    // Cut away just the rear wall in this view to reveal the terminal and feedthrough.
    color(pale) difference(){shown_body();translate([-50,shared_cavity[0].y-.5,2.41]) cube([100,32,70]);}
    board_pose(pcb_z) electronics();harness();battery_leads();usb_example();
}
else if(part=="soundpath") {
    // Bisect along the curved duct centreline. These cuts are preview-only.
    color(pale) sound_half() translate([0,0,rim]) shown_lid();
    color(brass) sound_half() at(voice,rim+horn_mount) rotate([0,0,horn_yaw]) shown_horn();
    sound_half() translate([0,0,rim+seat]){
        speaker_seal(); translate([0,0,-.5]) speaker_example();
    }
    sound_half() board_pose(pcb_z){board_example(); tf_example();}
}
else if(part=="assembly") assembly();
else if(part=="battery-service"){
    color(green) shown_body(); battery(pack_lift); battery_leads(pack_lift); usb_example();
    color(pale) translate([0,0,rim]) shown_lid();
    color(brass) at(voice,rim+horn_mount) shown_horn();
}
else if(part=="key-service"){
    // Both halves share the same cover height and view; left released, right bottomed.
    for(i=[0:1]) translate([28*i,0,0]) {
        color(pale) intersection(){
            translate([-on_board(key).x,-on_board(key).y,rim]) shown_lid();
            translate([-12,-1,rim-4]) cube([24,2,15]);
        }
        color(dark) translate([0,0,pcb_top]) rounded(15.6,15.6,1,11.1);
        color(brass) translate([0,0,pcb_top+key_stem-cap_engagement-key_travel*i]) cap_envelope();
    }
}
else if(part=="usb-service"){
    color(green) difference(){
        shown_body();
        translate([-52,18,4]) cube([22,54,70]);
    }
    battery(); board_pose(pcb_z) electronics(); battery_leads();usb_example();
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
        at([0,(i?-1:1)*(shared_cavity[1].y+10)],0) color(dark) linear_extrude(.35)
            text(i?"LID: FROM BELOW":"PCB: FROM ABOVE",size=4,halign="center",font="Liberation Sans:style=Bold");
    }
}
else assert(false,"unknown part");
