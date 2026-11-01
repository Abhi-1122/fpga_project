# usage: IN=routed.dcp PATCH=patch_B.tcl PREFIX=name vivado -mode batch -source patch.tcl
source common.tcl
set in $::env(IN); set patch $::env(PATCH); set pre $::env(PREFIX)
set t [clock milliseconds]; open_checkpoint $in; lap open_checkpoint $t
dump_state ${pre}_before.txt
set t [clock milliseconds]; source $patch; lap patch_set_INIT $t
set tp [clock milliseconds]
route_summary
puts "WNS [wns]"
lap check_route_and_timing $tp
set t [clock milliseconds]; write_checkpoint -force ${pre}_patched.dcp; lap write_checkpoint $t
dump_state ${pre}_after.txt
report_utilization -file ${pre}_util.rpt
set t [clock milliseconds]; write_verilog -mode funcsim -force ${pre}_funcsim.v; lap write_funcsim $t
