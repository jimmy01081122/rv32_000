# Use the same saved database, constraints and SS parasitics as the 100 MHz score.
source $::env(RV32_ROOT)/physical/asap7/baseline/report.tcl
set directory $::env(RV32_REPORT_DIR)
foreach {group pattern} {integer_prf u_int_prf.gen_int_prf_storage* fp_prf u_fp_prf.gen_fp_prf_storage* commit u_rob.commit_trace*} {
  set destinations [get_cells -quiet $pattern]
  if {[llength $destinations] == 0} {error "no destination registers for $group"}
  foreach input {dmem_rsp_rdata dmem_rsp_valid dmem_rsp_error} {
    set pathset [get_ports ${input}*]
    save_report $directory/${input}_to_${group}.rpt {report_checks -from $pathset -to $destinations -path_delay max -group_path_count 1 -format full_clock_expanded -fields {slew cap fanout input_pins nets}}
  }
}
