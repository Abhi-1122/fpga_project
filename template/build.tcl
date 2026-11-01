# usage: PART=.. CLK=.. SRC=file.v PREFIX=name vivado -mode batch -source build.tcl
source common.tcl
set part $::env(PART); set clk $::env(CLK); set src $::env(SRC); set pre $::env(PREFIX)
set lock [expr {[info exists ::env(LOCK)] ? $::env(LOCK) : 1}]
read_verilog $src
set t [clock milliseconds]
synth_design -top top -part $part -mode out_of_context -no_lc
lap synth $t
create_clock -name clk -period $clk [get_ports clk]
if {$lock} {
  foreach c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *_b*_l*}] {
    set_property LOCK_PINS {I0:A1 I1:A2 I2:A3 I3:A4 I4:A5 I5:A6} $c
  }
}
set t [clock milliseconds]; opt_design;  lap opt $t
set t [clock milliseconds]; place_design; lap place $t
set t [clock milliseconds]; route_design; lap route $t
stamp total_synth_to_route
write_checkpoint -force ${pre}_routed.dcp
route_summary
report_utilization -file ${pre}_util.rpt
report_timing_summary -file ${pre}_timing.rpt
puts "WNS [wns]"
dump_state ${pre}_state.txt
write_verilog -mode funcsim -force ${pre}_funcsim.v
