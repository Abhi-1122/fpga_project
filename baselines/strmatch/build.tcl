# DIR=<model dir with top.v>  PREFIX=x  PART  CLK  MODE=tmpl|plain : out-of-context build of one string-matcher variant (flow of baselines/lutram_cfglut5/build.tcl).
# tmpl adds -no_lc and LOCK_PINS on the explicit table LUT6 cells (as families/simplified/build.tcl); the table cells carry DONT_TOUCH in the RTL.
source common.tcl
set dir $::env(DIR); set pre $::env(PREFIX); set part $::env(PART); set clk $::env(CLK); set mode $::env(MODE)
create_project -name p -part $part -in_memory
add_files -norecurse [glob $dir/top.v]
set_property top top [current_fileset]
set flags [expr {$mode eq "tmpl" ? "-no_lc" : ""}]
set t [clock milliseconds]
synth_design -top top -mode out_of_context -directive PerformanceOptimized {*}$flags
lap synth $t
create_clock -name clk -period $clk [get_ports clk]
if {$mode eq "tmpl"} {
  set cells [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *tbl_s*_c*}]
  puts "TEMPLATE_LUT6_CELLS [llength $cells]"
  foreach c $cells { set_property LOCK_PINS {I0:A1 I1:A2 I2:A3 I3:A4 I4:A5 I5:A6} $c }
}
report_utilization -file ${pre}_util_synth.rpt
set t [clock milliseconds]; opt_design;       lap opt $t
set t [clock milliseconds]; place_design;     lap place $t
set t [clock milliseconds]; route_design;     lap route $t
set t [clock milliseconds]; phys_opt_design;  lap phys_opt $t
stamp total_synth_to_phys_opt
route_summary
puts "WNS [wns]"
write_checkpoint -force ${pre}_routed.dcp
report_utilization -file ${pre}_util.rpt
report_timing_summary -file ${pre}_timing.rpt
if {$mode ne "tmpl"} {
  # RAM group placement check (each RAM64M8 = 8 RAMD64E, must sit in one SLICEM)
  foreach c [get_cells -hier -filter {REF_NAME == RAMD64E}] { set p [file dirname [get_property NAME $c]]; lappend grp($p) [lindex [split [get_property LOC $c] /] 0] }
  set ng 0; set one 0; set sz 0; foreach p [array names grp] { incr ng; if {[llength [lsort -unique $grp($p)]] == 1} {incr one}; if {[llength $grp($p)] == 8} {incr sz} }
  puts "RAMGROUPS parents=$ng in_one_slice=$one with_8_RAMD64E=$sz"
}
set t [clock milliseconds]; write_verilog -mode funcsim -force ${pre}_funcsim.v; lap write_funcsim $t
