# Replay the five SS worst request endpoints of each core on both implementations.
set root $::env(RV32_ROOT)
set out $::env(RV32_REPORT_DIR)
if {$::env(RV32_CORNER) ne "SS" || $::env(RV32_PERIODS_PS) ne "10000"} {
  error "matched path comparison requires SS at 10000 ps"
}
source $root/physical/asap7/baseline/report.tcl

proc match_ports {out bit destinations} {
  file mkdir $out
  set prefix [format {int_ex0_req_q[%d]$} $bit]
  set launch {}
  foreach reg [get_cells int_ex0_req_q*] {
    if {[string first $prefix [get_full_name $reg]] == 0} { lappend launch $reg }
  }
  if {[llength $launch] != 1} { error "ambiguous or unavailable EX0 launch $bit" }
  foreach name $destinations {
    set dest {}
    foreach port [get_ports dmem_req_*] {
      if {[get_full_name $port] eq $name} { lappend dest $port }
    }
    if {[llength $dest] != 1} { error "missing request port $name" }
    set bus [lindex [split $name "\["] 0]
    save_report $out/${bus}.rpt {
      report_checks -from $launch -to $dest -path_delay max -group_path_count 1 \
          -format full_clock_expanded -fields {slew cap fanout input_pins}
    }
  }
}

match_ports $out/C 71 {{dmem_req_addr[17]} {dmem_req_wdata[11]} {dmem_req_byte_en[2]} dmem_req_valid dmem_req_wen}
match_ports $out/D 190 {{dmem_req_addr[7]} {dmem_req_wdata[27]} {dmem_req_byte_en[1]} dmem_req_valid dmem_req_wen}
