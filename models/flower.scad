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
board_r=34;
usb_face=sqrt(board_r*board_r-4.6*4.6);
board_shift=5.5;
pcb_offset=[0,board_shift];
function on_board(p)=p+pcb_offset;
module board_pose(z){at(pcb_offset,z) children();}
board_holes=[[-16,-24],[5.2,21.85],[4,-25]];
holes=[for(p=board_holes) on_board(p)];
key=[-19.5,-12];
mic=[21.5,-14];
boot=[-13.4,11.3]; // estimated from Waveshare's pinout image, referenced to J1 pin 1
voice=[10,12];
speaker=[30,20,9];
speaker_gap=.8;  // each side of the rigid speaker frame
pcb_top=pcb_z+1.6;
socket_max=8.7;
amp_stack=socket_max+15; // includes module board, terminals and plug, measured from carrier top
wire_bend=10;
amp_clear_z=pcb_top+amp_stack+wire_bend+1.5-rim;
amp_at=on_board([13.62,7.5]);
seat=amp_clear_z+10.5; // a 10 mm speaker and 0.5 mm adhesive cannot enter the cable envelope
pod=seat+6-panel;
cap_height=18;
cap_engagement=3;
key_stem=15.1;
key_travel=4.3;
lid_gap=.5;      // radial slip-fit allowance at the three centring tabs
guide_depth=1.6;
lid_boss_r=3.8;
fasteners=[for(a=[-72,2,190]) [(body_r-3.85)*cos(a),(body_r-3.85)*sin(a)]];
assert(min([for(p=fasteners) norm(p-pcb_offset)])-lid_boss_r>board_r+.5,"Lid posts must clear the offset board");
assert(body_r-wall-board_shift-board_r>.6,"PCB must drop into cylindrical wall");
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
module pillar(p,top,base,r=4.2) {
    at(p,base) difference(){
        cylinder(r=r,h=top-base);
        translate([0,0,top-base-7]) cylinder(d=3,h=7+eps);
        translate([0,0,top-base-5.2]) cylinder(d=4.7,h=5.2+eps);
    }
}
// Bottom cross-sections ease into the circular upper wall. A softly squared
// foot makes room for the pack's corners without a bulky cylindrical skirt.
module pot_loft(inset=0){
    sides=96; rings=18; base_rx=37.4; base_ry=39.2;
    function point(i,j)=let(t=i/rings, a=360*j/sides,
        s=t*t*(3-2*t),
        r=min(body_r-.05-inset,pow(pow(abs(cos(a))/(base_rx-inset),3.15)+pow(abs(sin(a))/(base_ry-inset),3.15),-1/3.15)))
        [cos(a)*(r*(1-s)+(body_r-inset)*s),sin(a)*(r*(1-s)+(body_r-inset)*s),
         -inset*.02+t*(deck+.15+inset*.02)];
    polyhedron(points=[for(i=[0:rings],j=[0:sides-1]) point(i,j)],
        faces=concat([[for(j=[0:sides-1]) j]],
          [for(i=[0:rings-1],j=[0:sides-1],k=[0:1])
             let(a=i*sides+j,b=i*sides+(j+1)%sides) k==0?[a,a+sides,b+sides]:[a,b+sides,b]],
          [[for(j=[sides-1:-1:0]) rings*sides+j]]),convexity=6);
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
panel_face=board_shift+usb_face+1.8;
panel_back=board_shift+usb_face+.5;
usb_port=[14.8,8.8]; // accepts a straight 13 x 7 overmould, clearance even past the shoulder
module port_frame(){children();} // external mating direction = rear (+Y)
module port_slice(radius,w,h,depth) {
    translate([0,radius,usb_z]) rotate([90,0,0]) rounded(w,h,1.9,depth);
}
module usb_passage(){
    port_frame(){
        port_slice(body_r+3,usb_port.x,usb_port.y,body_r+4-panel_back);
        hull(){
            port_slice(panel_face+eps,17.4,11.4,eps);
            port_slice(body_r+3,25.4,19.4,eps);
        }
    }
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
            for(p=fasteners) pillar(p,rim,deck+2.39,lid_boss_r);
            // A flat, reinforced seat in the curved wall; keep its back clear on vertical assembly.
            intersection(){
                cylinder(r=body_r,h=rim);
                port_frame() port_slice(body_r+.2,24,16,body_r+.2-panel_back);
            }
            for(z=[deck+1.4,rim-3]) bead(body_r-.3,z,.5);
        }
        // Battery wire feeds through the deck beside the glued box.
        at(wire_slot,deck-.1) rounded(4,8,1.6,3);
        at(wire_slot+[.6,7.5],deck-.1) rounded(4,2.4,1,3);
        usb_passage();
    }
}
module face(){
    difference(){
        union(){
            cylinder(r=body_r,h=panel);
            bead(body_r-.65,1.25,.75);
            for(a=[43,125,230]) rotate([0,0,a-12]) rotate_extrude(angle=24)
                polygon([[body_r-wall-lid_gap-1.6,-guide_depth],[body_r-wall-lid_gap-.4,-guide_depth],
                         [body_r-wall-lid_gap,-guide_depth+.5],[body_r-wall-lid_gap,eps],
                         [body_r-wall-lid_gap-1.6,eps]]);
            at(voice,0) hull(){
                rounded(38,28,4,1);
                translate([0,0,pod]) rounded(34.8,24.8,3,panel);
            }
            at(amp_at,0) hull(){
                rounded(28,27,3,1);
                translate([0,0,amp_clear_z]) rounded(27,26,2.4,panel);
            }
            at(on_board([-7.38,11]),0) hull(){
                rounded(25,33,3,1);
                translate([0,0,5]) rounded(23.8,31,2.2,panel);
            }
            at(voice,pod+panel-.1) difference(){cylinder(r=11.4,h=2);cylinder(r=9.1,h=2.1);}
            at(on_board(mic),0) cylinder(d1=23,d2=21,h=2.1+panel);
        }
        at(amp_at,-eps) rounded(24.4,23.4,1.4,amp_clear_z+eps);
        at(on_board([-7.38,11]),-eps) rounded(20.8,28.5,1.1,5+eps);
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
        at(on_board(key),-eps) rounded(20.4,20.4,1.8,9);
        at(on_board(mic),-eps) cylinder(d=18,h=2.1+eps);
        through(on_board(mic),0,2.1+panel+eps,3.4);
        through(on_board(boot),-eps,panel+5+2*eps,3.8);
        for(p=fasteners) through(p,-eps,panel+.3);
    }
}
// The circular spigot stays vertical; the bend points toward the listener (-Y).
horn_steps=78; horn_sides=192; horn_roll_steps=12;
horn_spigot=3; horn_od=17.6; horn_neck_wall=1.55;
horn_petal_wall=1.8; horn_lip_d=2.7;
function horn_ease(t)=let(u=max(0,min(1,t))) u*u*(3-2*u);
function horn_wall(t)=horn_neck_wall+(horn_petal_wall-horn_neck_wall)*horn_ease(t/.4)
                      +(horn_lip_d-horn_petal_wall)*horn_ease((t-.90)/.10);
function horn_unit(v)=v/norm(v);
function horn_station(i)=(i/horn_steps)^1.16;
// This shoulder starts tangent to the insertion cylinder but opens within the
// first few millimetres. The later flare unfolds ahead of the button.
function horn_shoulder(t,h)=(1+h*h)*t*t/(t*t+h*h);
function horn_section(t)=
    let(q=1-t, p0=[0,0,horn_spigot], p1=p0+[0,0,17], p2=p0+[0,-22,50],
        p3=p0+[0,-31,44], p4=p0+[0,-36.5,45.1], p5=p0+[0,-42,46.2],
        c=q^5*p0+5*q^4*t*p1+10*q^3*t^2*p2+10*q^2*t^3*p3+5*q*t^4*p4+t^5*p5,
        d=q^4*(p1-p0)+4*q^3*t*(p2-p1)+6*q^2*t^2*(p3-p2)
          +4*q*t^3*(p4-p3)+t^4*(p5-p4),
        // Ease the section tilt into the bend after the shoulder starts to
        // open, so the outside skin never rolls back into the socket.
        v=horn_unit([0,d.y*horn_ease(t/.12),d.z]))
    [c,v,[0,v.z,-v.y],(horn_od-horn_neck_wall)/2+7.20*horn_shoulder(t,.059)
        +20.275*max(0,(t-.34)/.66)^1.85,
     8.5*(.12*horn_shoulder(t,.15)+.88*t^2.2),3.6*t^3,t];
// Ease both flanks of the bend around the key's vertical finger approach.
// The smooth radial map stays strictly increasing and fades out before the lip.
function horn_flank(p,t)=
    let(k=on_board(key)-voice, d=[p.x-(p.x<0?-abs(k.x):abs(k.x)),p.y-k.y,0],
        r=norm(d), u=max(0,17.4-r), fade=1-horn_ease((t-.74)/.14))
    p+d*(fade*u*u/((u+2.3)*max(r,.001)));
function horn_surface(s,a)=
    let(k=(1-cos(6*a))/2, bloom=k+.32*k*(1-k), r=s[3]+s[4]*bloom)
    horn_flank(s[0]+[r*cos(a),0,0]+s[2]*(r*sin(a))+s[1]*(s[5]*(bloom-.5)),s[6]);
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
    polyhedron(points=[for(r=loops) each r],
        faces=[for(i=[0:len(loops)-1],j=[0:horn_sides-1])
            let(k=(i+1)%len(loops),h=(j+1)%horn_sides,
                a=i*horn_sides+j,b=i*horn_sides+h,c=k*horn_sides+h,d=k*horn_sides+j)
            each [[a,d,c],[a,c,b]]],convexity=12);
}
module keycap(){
    // Closed top and independent cruciform stem barrel. The lower skirt clears
    // the switch housing at bottom-out; the blind socket sets seating depth.
    difference(){
        union(){
            difference(){
                hull() {rounded(18,18,1.8,5);translate([0,0,cap_height-1]) rounded(14,14,2.0,1);}
                hull() {
                    translate([0,0,-eps]) rounded(16.5,16.5,1.25,5.5);
                    translate([0,0,cap_height-2.4]) rounded(11.9,11.9,1,1);
                }
            }
            cylinder(d=5.8,h=cap_height-1);
        }
        for(a=[0,90]) rotate([0,0,a]) translate([0,0,(cap_engagement-eps)/2])
            cube([4.4,1.45,cap_engagement+eps],center=true);
    }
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
        cylinder(r=board_r,h=1.6);
        translate([-10,usb_face,-eps]) cube([20,4,2]);
        for(p=board_holes) through(p,-.1,2);
    }
    for(b=[[-7.38,9.84,18,23.5],[13.62,7.5,21,20],[-.45,-16.35,18.5,18.5]]){
        color([.12,.35,.44]) at([b.x,b.y],10.1) rounded(b[2],b[3],1,1.6);
    }
    for(row=[[-15,9.84,2.6,22.9],[.24,9.84,2.6,22.9],[13.62,0,17.8,2.6],
             [-8.2,-16.35,2.6,15.2],[mic.x-3.81,-14,2.6,7.62],[mic.x+3.81,-14,2.6,7.62]])
        at([row.x,row.y],1.6+4.25) color(dark) cube([row[2],row[3],8.5],center=true);
    color([.60,.65,.66]) at([-7.38,20],12.6) cube([9,7,3.4],center=true);
    color(pale) at(boot,12.4) cylinder(d=2.3,h=.9);
    // Indicative terminal and white plug; fit checks use the entire amp footprint at max height.
    color([.23,.38,.55]) at([9,13.8],11.7) rounded(9,7,1,7.5);
    color(pale) at([19,13.8],11.7) rounded(7,6,1,6.2);
    // The V474 pins project from its metal-slot side: white pin labels face up.
    color([.65,.65,.62]) at([3.5,-16.35],9.2) cube([15.8,14,1.8],center=true);
    color(pale) at([-2.2,-16.35],11.72) linear_extrude(.12) text("V474",size=1.6);
    color([.18,.31,.35]) at(mic,10.1) cylinder(d=16,h=1.6);
    color(brass) at(mic,11.7) cylinder(d=4,h=1.2);
    color(dark) at(key,1.6) rounded(15.6,15.6,1,11.5);
    color(dark) at([14,15],2.65) cube([3,3,2.1],center=true);
    color([.65,.68,.68]) at([0,usb_face-3.675],3.25) difference(){
        cube([8.94,7.35,3.3],center=true);
        translate([0,2,0]) cube([8.3,5,2.5],center=true);
    }
    for(p=[[21.5,15],[11.4,-7.8]]) color([.38,.39,.39]) at(p,3.1) cube([5.5,5.5,3],center=true);
    color([.22,.25,.26]) at([28.55,-2],1.6) cylinder(d=6.3,h=11.2);

    // Two top screw heads; bare leads enter from +Y, never through the PCB.
    color([.12,.45,.24]) at([-22.54,13.3],1.6) difference(){
        rounded(10.16,9.8,.3,13.8);
        for(x=[-2.54,2.54]){
            translate([x,0,12.4]) cylinder(d=3.5,h=1.5);
            translate([x,5,4.7]) rotate([90,0,0]) cylinder(d=3,h=4);
        }
    }
    for(x=[-20,-25.08]) color([.66,.68,.67]) at([x,13.3],14.1) difference(){
        cylinder(d=3,h=.65); translate([-2,-.25,.25]) cube([4,.5,.5]);
    }
}
module harness(){
    for(i=[0:1]) {
        x=-20-5.08*i;
        pts=[[-21,-31.25,deck-3],[-22.4-i*1.5,-32.1,deck-3],[-25.4-i*.9,-29,deck-3],[-32-i,-17,deck-2.8],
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
module assembly(gap=0){
    translate([0,0,-gap*.45]) battery();
    color(green) body();
    board_pose(pcb_z+gap) electronics();
    if(gap==0) harness();
    color(pale) at(on_board(key),pcb_top+key_stem-cap_engagement+gap) keycap();
    color(dark) at(voice,rim+seat-speaker.z+gap*1.65) rounded(speaker.x,speaker.y,1.4,speaker.z);
    color(pale) translate([0,0,rim+gap*2]) face();
    color(brass) at(voice,rim+pod+panel+gap*2.8) horn();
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
        at(p*(prefix=="H"?.69:.76),top+.5) color(col) linear_extrude(.25)
            text(str(prefix,i+1),size=3.1,halign="center",valign="center",font="Liberation Sans:style=Bold");
    }
}
if(part=="body") body();
else if(part=="lid") translate([0,0,3.2]) face();
else if(part=="horn") horn();
else if(part=="keycap") translate([0,0,cap_height]) rotate([180,0,0]) keycap();
else if(part=="exploded") assembly(27);
else if(part=="rear") rotate([180,0,0]) assembly();
else if(part=="wiring") {
    // Cut away just the rear wall in this view to reveal the terminal and feedthrough.
    color(pale) difference(){body();translate([-50,24,deck+2.41]) cube([100,30,50]);}
    battery();board_pose(pcb_z) electronics();harness();
}
else if(part=="soundpath") {
    // Bisect along the curved duct centreline. These cuts are preview-only.
    color(pale) sound_half() translate([0,0,rim]) face();
    color(brass) sound_half() at(voice,rim+pod+panel) horn();
    color(dark) sound_half() at(voice,rim+seat-speaker.z) rounded(speaker.x,speaker.y,1.4,speaker.z);
}
else if(part=="assembly") assembly();
else if(part=="battery-service"){color(green) body(); battery(64);}
else if(part=="key-service"){
    // Both halves share the same cover height and view; left released, right bottomed.
    for(i=[0:1]) translate([28*i,0,0]) {
        color(pale) intersection(){
            translate([-on_board(key).x,-on_board(key).y,rim]) face();
            translate([-10.7,-2,rim-1]) cube([21.4,12.7,12]);
        }
        color(dark) translate([0,0,pcb_top]) rounded(15.6,15.6,1,11.1);
        color(brass) translate([0,0,pcb_top+key_stem-cap_engagement-key_travel*i]) keycap();
    }
}
else if(part=="usb-service"){
    color(green) body(); board_pose(pcb_z) electronics(); usb_example();
}
else if(part=="screw-map"){
    color(pale) render() body();
    guide_marks(holes,pcb_z,"H",[0,.30,.24]);
    guide_marks(fasteners,rim,"L",[.66,.20,.02]);
}
else assert(false,"unknown part");
