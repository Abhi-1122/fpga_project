# unchanged copy of families/simplified/build.tcl (template branch used here for the L template reference build)
# MODE=tmpl|trained  DIR=<model dir>  PREFIX=x  PART=xcu50-fsvh2104-2-e  CLK=3.333
# Same flow for both modes except: template adds -no_lc (LUT combining off) and LOCK_PINS on the explicit table LUT6 cells.
source common.tcl
set mode $::env(MODE); set dir $::env(DIR); set pre $::env(PREFIX); set part $::env(PART); set clk $::env(CLK)
create_project -name p -part $part -in_memory
set sub [expr {$mode eq "tmpl" ? "tmpl" : "trained"}]
set srcs [concat [glob -nocomplain $dir/$sub/*.v] [glob -nocomplain $dir/$sub/*.vhd]]
add_files -norecurse $srcs
set mems [glob -nocomplain $dir/$sub/*.mem]
if {[llength $mems]} { add_files -norecurse $mems; foreach f $mems { set_property used_in_synthesis true [get_files $f] } }
set_property top top [current_fileset]
set flags [expr {$mode eq "tmpl" ? "-no_lc" : ""}]
set t [clock milliseconds]
synth_design -top top -mode out_of_context -directive PerformanceOptimized {*}$flags
lap synth $t
create_clock -name clk -period $clk [get_ports clk]
set nlut6 [llength [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *t_*_b*_l*}]]
puts "TEMPLATE_LUT6_CELLS $nlut6"
if {$mode eq "tmpl"} {
  foreach c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *t_*_b*_l*}] {
    set_property LOCK_PINS {I0:A1 I1:A2 I2:A3 I3:A4 I4:A5 I5:A6} $c
  }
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
write_verilog -mode funcsim -force ${pre}_funcsim.v
