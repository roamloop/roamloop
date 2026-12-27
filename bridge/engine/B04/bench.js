/* Controlled counterfactual. Fixture offsets are design assumptions, not measurements. */
'use strict';
const G=require('./measure'), B=require('./scene'), {compact}=require('./report');
const mounts=[
  {id:'A',x:3.25,zero:4.75,tilt:-.09,noise:11,jig:{x:.35,zero:.5}},
  {id:'B',x:-5.5,zero:-2.25,tilt:.11,noise:16,jig:{x:-.5,zero:-.65}}
];
const targets=[-78,-42,-16,9,31,68,88];
const methods=['unchanged','fixture','one_frame','second_view','center_only'];
function run() {
  const start=performance.now(),rows=[],summary={};
  for(const [m,mount] of mounts.entries()){
    for(const [i,target] of targets.entries()){
      for(const method of methods) {
        const pose=method==='fixture'?{...mount,...mount.jig}:method==='center_only'?{...mount,x:mount.jig.x}:mount;
        const r={mount:mount.id,target,method,shaft:null,first_pass:null,
          actual_error_mm:null,pixel_error_mm:null,positive_angular_overrun_deg:null,
          observations:0,actions:0,simulation_calibration_ms:0,software_calibration_ms:0,
          manual_ms:null,hardware_overshoot:null};
        rows.push(r);
        try{
          let axis=target;
          if(method==='one_frame'||method==='second_view'){
            const t=performance.now();
            const frame=B.render({...pose,angle:pose.zero,seed:101+7*m+i});
            const {model}=B.calibrate([frame]);
            r.observations=1;
            if(method==='second_view') {
              // Change only the viewing angle. The shaft stays at zero.
              const other=G.measure(B.render({...pose,angle:pose.zero,tilt:-pose.tilt,seed:1401+7*m+i}));
              G.requireThat(G.dist(other.center,model.center)<.4,'changed mount');
              model.center=model.center.map((v,i)=>(v+other.center[i])/2);
              model.zero+=G.delta(other.angle,model.zero)/2;
              r.observations++;
            }
            axis=G.plan(model,target).best.axis;
            r.software_calibration_ms=performance.now()-t;
          }
          if(Math.abs(axis)>110)throw Error('travel');
          r.actions=1;r.shaft=axis;
          const a=pose.zero+axis;
          const image=G.measure(B.render({...pose,angle:a,seed:801+7*m+i}));
          // Independent metric uses ground truth here only, with the sheet target fixed.
          const x=pose.x+50*(Math.sin(a*Math.PI/180)-Math.sin(target*Math.PI/180));
          const y=50*(Math.cos(target*Math.PI/180)-Math.cos(a*Math.PI/180));
          r.actual_error_mm=Math.hypot(x,y);
          r.pixel_error_mm=G.dist(image.end,G.tip([0,0],target));
          r.first_pass=r.actual_error_mm<=1.5;
          const required=Math.atan2(50*Math.sin(target*G.rad)-pose.x,50*Math.cos(target*G.rad))/G.rad;
          r.absolute_angle_error_deg=Math.abs(G.delta(a,required));
          r.radial_floor_mm=Math.abs(Math.hypot(50*Math.sin(target*G.rad)-pose.x,50*Math.cos(target*G.rad))-50);
          r.unreachable=r.radial_floor_mm>1.5;
          r.positive_angular_overrun_deg=Math.max(0,(a-required)*Math.sign(axis));
        } catch(e){r.unknown_reason=e.message;}
      }
    }
  }
  for(const method of methods) {
    const all=rows.filter(r=>r.method===method),known=all.filter(r=>r.first_pass!==null);
    const mean=k=>known.length?known.reduce((n,r)=>n+r[k],0)/known.length:null;
    const count=known.filter(r=>r.first_pass).length;
    summary[method]={n:all.length,pass:count,miss:known.length-count,unknown:all.length-known.length,
      first_pass_rate:count/all.length,miss_rate:(known.length-count)/all.length,
      mean_error_mm:mean('actual_error_mm'),
      mean_abs_angle_error_deg:mean('absolute_angle_error_deg'),
      mean_radial_floor_mm:mean('radial_floor_mm'),unreachable:known.filter(r=>r.unreachable).length,
      mean_overrun_deg:mean('positive_angular_overrun_deg'),
      mean_software_calibration_ms:mean('software_calibration_ms'),manual_ms:null,physical_overshoot:null};
  }
  return compact({schema_version:'1.0',project_id:'B04',case_id:'controlled',
    input_kind:'synthetic',evidence_kind:'simulation',config:{mounts,targets,methods,
      max_abs_axis_deg:110,max_actions:1,max_reference_frames:2,max_retries:0},
    expected:{max_tip_error_mm:1.5},observed:{summary,rows},outcome:'complete',
    elapsed_ms:performance.now()-start,cost:{external_paid:0,device_minutes:null},
    limitations:['Fixture errors are assumed. No real mounting, dynamics, motion or human timing.',
      'Software timing includes synthetic zero frame generation. Each target restarts at home.'],
    evidence_paths:['bench.js','templates/ruler.svg']});
}
module.exports=run;
