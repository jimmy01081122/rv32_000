# Run in a fresh OpenROAD process for each library corner.
set root $::env(RV32_ROOT)
set out $::env(RV32_REPORT_DIR)
file mkdir $out
if {$::env(RV32_PATH_MODE) eq "global-route"} {
  source $root/physical/asap7/baseline/report.tcl
} elseif {$::env(RV32_PATH_MODE) eq "mapped"} {
  source $root/physical/asap7/baseline/timing_common.tcl
  read_lef $platform/lef/asap7_tech_1x_201209.lef
  read_lef $platform/lef/asap7sc7p5t_28_R_1x_220121a.lef
  read_verilog $::env(RV32_NETLIST)
  link_design rv32_ooo_core
  read_sdc $::env(RV32_SCREEN_SDC)
  save_report $out/setup.rpt {report_checks -path_delay max -group_path_count 5 -format full_clock_expanded}
  save_report $out/hold.rpt {report_checks -path_delay min -group_path_count 5 -format full_clock_expanded}
} else {
  error "unknown timing mode"
}
foreach bus {dmem_req_valid dmem_req_wen dmem_req_addr dmem_req_byte_en dmem_req_wdata} {
  set dest [get_ports ${bus}*]
  if {![llength $dest]} { error "missing output $bus" }
  save_report $out/$bus.rpt {report_checks -to $dest -path_delay max -group_path_count 1 -format full_clock_expanded -fields {slew cap fanout input_pins nets}}
}
