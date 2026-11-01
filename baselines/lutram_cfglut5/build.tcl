# DIR=<model dir with top.v>  PREFIX=x  PART  CLK   : R2 flow (families/simplified/build.tcl, trained branch) for the runtime-writable netlists.
# synth_design -mode out_of_context -directive PerformanceOptimized; clock created after synthesis; opt, place, route, phys_opt; same as R2.
# No DONT_TOUCH, LOCK_PINS or -no_lc: the RAM/CFGLUT5 primitives are inferred or instantiated and left to the tools.
source common.tcl
set dir $::env(DIR); set pre $::env(PREFIX); set part $::env(PART); set clk $::env(CLK)
create_project -name p -part $part -in_memory
add_files -norecurse [glob $dir/top.v]
set_property top top [current_fileset]
set t [clock milliseconds]
synth_design -top top -mode out_of_context -directive PerformanceOptimized
lap synth $t
create_clock -name clk -period $clk [get_ports clk]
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
# RAM group placement check (RAM64M8 decomposes into 8 RAMD64E per group; the group must sit in one SLICEM): per parent cell, the set of distinct SLICE locations
foreach c [get_cells -hier -filter {REF_NAME == RAMD64E}] { set p [file dirname [get_property NAME $c]]; lappend grp($p) [lindex [split [get_property LOC $c] /] 0] }
set ng 0; set one 0; set sz 0; foreach p [array names grp] { incr ng; if {[llength [lsort -unique $grp($p)]] == 1} {incr one}; if {[llength $grp($p)] == 8} {incr sz} }
puts "RAMGROUPS parents=$ng in_one_slice=$one with_8_RAMD64E=$sz"
set t [clock milliseconds]; write_verilog -mode funcsim -force ${pre}_funcsim.v; lap write_funcsim $t
