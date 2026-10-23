# MODE=tmpl|orig SRC=<dir with vhd (tmpl dir or orig dir)> [MEMDIR=<mem dir>] PREFIX=x PART=.. CLK=.. [DIN_W DOUT_W]
source common.tcl
set mode $::env(MODE); set src $::env(SRC); set pre $::env(PREFIX); set part $::env(PART); set clk $::env(CLK)
create_project -name p -part $part -in_memory
foreach ext {vhd v} { set fs [glob -nocomplain $src/*.$ext]; if {[llength $fs]} { add_files -norecurse $fs } }
add_files -norecurse chip.v
if {$mode eq "orig" && [info exists ::env(MEMDIR)] && [file isdirectory $::env(MEMDIR)]} {
  set mems [glob $::env(MEMDIR)/*.mem]
  add_files -norecurse $mems
  foreach f $mems { set_property used_in_synthesis true [get_files $f] }
}
set_property top chip [current_fileset]
set_property generic "DIN_W=$::env(DIN_W) DOUT_W=$::env(DOUT_W)" [current_fileset]
set t [clock milliseconds]
synth_design -top chip -part $part -directive PerformanceOptimized -retiming {*}[expr {$mode eq "tmpl" ? "-no_lc" : ""}]
lap synth $t
create_clock -name clk -period $clk [get_ports clk]
set_property SEVERITY {Warning} [get_drc_checks {NSTD-1 UCIO-1}]
if {$mode eq "tmpl"} {
  foreach c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *t_*_b*_l*}] { set_property LOCK_PINS {I0:A1 I1:A2 I2:A3 I3:A4 I4:A5 I5:A6} $c }
}
set t [clock milliseconds]; opt_design;      lap opt $t
set t [clock milliseconds]; place_design;    lap place $t
set t [clock milliseconds]; route_design;    lap route $t
set t [clock milliseconds]; phys_opt_design; lap phys_opt $t
stamp implementation_total
route_summary; puts "WNS [wns]"
write_checkpoint -force ${pre}_routed.dcp
set t [clock milliseconds]; write_bitstream -force -bin_file ${pre}; lap write_bitstream $t
stamp full_flow_total
