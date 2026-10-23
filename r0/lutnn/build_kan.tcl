# MODE=tmpl|orig  DIR=<gen dir>  [MEMTAG=A|Brand|Bpert]  PREFIX=x  PART=..  CLK=..
source common.tcl
set mode $::env(MODE); set dir $::env(DIR); set pre $::env(PREFIX); set part $::env(PART); set clk $::env(CLK)
create_project -name p -part $part -in_memory
if {$mode eq "tmpl"} {
  set td [expr {[info exists ::env(TMPLDIR)] ? $::env(TMPLDIR) : "tmpl"}]
  add_files -norecurse [glob $dir/$td/*.vhd]
  set flags {-no_lc}
} else {
  add_files -norecurse [glob $dir/orig/*.vhd]
  set mems [glob $dir/orig/mem$::env(MEMTAG)/*.mem]
  add_files -norecurse $mems
  foreach f $mems { set_property used_in_synthesis true [get_files $f] }
  set flags {}
}
set_property top top [current_fileset]
set t [clock milliseconds]
synth_design -top top -mode out_of_context -directive PerformanceOptimized -retiming {*}$flags
lap synth $t
create_clock -name clk -period $clk [get_ports clk]
set nlut6 [llength [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *t_*_b*_l*}]]
puts "TEMPLATE_LUT6_CELLS $nlut6"
if {$mode eq "tmpl"} {
  foreach c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *t_*_b*_l*}] {
    set_property LOCK_PINS {I0:A1 I1:A2 I2:A3 I3:A4 I4:A5 I5:A6} $c
  }
}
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
write_verilog -mode funcsim -force ${pre}_funcsim.v
