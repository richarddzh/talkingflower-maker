// Case coordinates, +Y rear. Literal envelopes and route stations also feed check_fit.py.
pack_nominal=[47,16.5,62.5];
pack_gauge=[48,17.5,63.5];
// Illustrative service pose only; the bucket has no locator or divider.
pack_center=[14,49.6];
shared_cavity=[[-38,39.6,2.4],[39,59.6,68.4]];
case_wall=1.7;
rear_chord=37.2;
grip_radius=13;
pack_lift=66;
bridge_top=16.5;
// x, width, sill, shoulder, crown, crown width. Feedthrough axes run along Y.
usb_port=[-29.1,16.8,2.5,9.75,14.30,7.7];
wire_port=[-15.45,6.4,4,10.4,12.4,2.4];
// First station follows the mated native plug; flat tail width along X.
usb_tail=[[-20.6,15.89,26.05],[-20.6,18.8,25.3],[-20.8,21.5,22.4],[-21.2,24,16],[-22.1,26,11],[-23.4,28.5,8.8],[-24.8,30.9,8],[-25.9,33.2,8],[-26.8,35.6,8],[-27.6,38.4,8],[-28.4,42.6,8],[-28.7,45.3,8.7],[-28.7,47.6,10.5],[-28.7,49.1,13],[-28.7,49.6,16],[-28.7,49.6,43]];
parked_usb=[[-35.7,46.1,43],[-21.7,53.1,63]];
// Two parallel leads, 1.6 mm pitch across X. Bights pay out when lifting the box.
wire_path=[[15,23,8],[9,27,7],[-12,27,7],[-15.45,30,7],[-15.45,42.6,7],[-15.45,44.6,9],[-15.45,44.6,58],[-15.45,45.6,60],[-15.45,47.6,60],[-15.45,48.6,58],[-15.45,48.6,11],[-15.45,49.8,8.5],[-15.45,51.8,7.5],[-15.45,53.8,8.5],[-15.45,55,11],[-15.45,55,61],[-14,55,65],[-12,55,66.8],[-9,55,66.8],[-8,55,64.9]];
// Bottom access: [centre X, Y start/end, mouth width, cable-side throat width, saddle Z].
under_usb=[-28.9,14.2,36.8,16.8,16.8,2.5];
under_wire=[-15.45,32,37.5,6.4,5.6,4];
usb_drop=[-24,17.5,17,10];
usb_go=[14,7,20];
wire_go=[4.4,4.4];
// The flexible leads run one above the other between the J3 header and L2.
j10_leads=[[[19,24,12.8],[28,14,14.9],[30.25,10,14.9],[30.25,-22,14.9],[25,-27,14.9],[19,-30,14.9],[-12,-30,15.1],[-13.3,-29,15.1],[-13.3,-27.45,15.1]],[[18,25,12.8],[28,14,16.6],[30.25,10,16.6],[30.25,-22,16.6],[25,-27,16.6],[19,-28.8,16.6],[-8.8,-28.8,16.6],[-9.8,-28.45,15.1],[-9.8,-27.45,15.1]]];
usb_bend_radius=4;
