# IN=routed.dcp PATCH=patch_x.txt PREFIX=x
source common.tcl
set in $::env(IN); set pf $::env(PATCH); set pre $::env(PREFIX)
set t [clock milliseconds]; open_checkpoint $in; lap open_checkpoint $t
puts "WNS_BEFORE_PATCH [wns]"
dump_state ${pre}_before.txt
set want {}
set f [open $pf]; foreach line [split [read $f] "\n"] { if {$line ne ""} { lappend want [split $line " "] } }; close $f
set t [clock milliseconds]
foreach c [get_cells -hier -filter {REF_NAME == LUT6}] { set idx([lindex [split [get_property NAME $c] /] end]) $c }
lap index_cells $t
puts "PATCH_CELLS [llength $want]  indexed_LUT6 [array size idx]"
set t [clock milliseconds]
foreach w $want { set_property INIT [lindex $w 1] $idx([lindex $w 0]) }
lap patch_set_INIT $t
set tp [clock milliseconds]; route_summary; puts "WNS [wns]"; lap check_route_and_timing $tp
# exhaustive content check: read back every table LUT INIT
set bad 0
foreach w $want { if {[string toupper [get_property INIT $idx([lindex $w 0])]] ne [string toupper [lindex $w 1]]} { incr bad } }
puts "READBACK cells=[llength $want] mismatches=$bad"
set nlock 0; foreach w $want { if {[get_property LOCK_PINS $idx([lindex $w 0])] ne ""} { incr nlock } }
puts "LOCK_PINS still set on $nlock / [llength $want] cells"
set t [clock milliseconds]; write_checkpoint -force ${pre}_patched.dcp; lap write_checkpoint $t
dump_state ${pre}_after.txt
report_utilization -file ${pre}_util.rpt
set t [clock milliseconds]; write_verilog -mode funcsim -force ${pre}_funcsim.v; lap write_funcsim $t
