# IN=routed.dcp  DIR=<model dir>  PREFIX=x  TAGS="A B" : set INIT of the explicit table LUT6 cells of the routed random-content template to the contents of patch_<tag>.txt
# (each tag starts again from the routed checkpoint state; every tag overwrites every table cell), check readback, routes and timing, write a funcsim netlist per tag.
source common.tcl
set in $::env(IN); set dir $::env(DIR); set pre $::env(PREFIX); set tags $::env(TAGS)
set t [clock milliseconds]; open_checkpoint $in; lap open_checkpoint $t
puts "WNS_BEFORE_PATCH [wns]"
dump_state ${pre}_before.txt
set t [clock milliseconds]
foreach c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *tbl_s*_c*}] { set idx([get_property NAME $c]) $c }
lap index_cells $t
foreach tag $tags {
  set want {}
  set f [open $dir/patch_$tag.txt]; foreach line [split [read $f] "\n"] { if {$line ne ""} { lappend want [split $line " "] } }; close $f
  puts "PATCH_CELLS $tag [llength $want]  indexed_LUT6 [array size idx]"
  set t [clock milliseconds]
  foreach w $want { set_property INIT [lindex $w 1] $idx([lindex $w 0]) }
  lap patch_set_INIT_$tag $t
  set tp [clock milliseconds]; route_summary; puts "WNS_AFTER_$tag [wns]"; lap check_route_and_timing_$tag $tp
  set bad 0
  foreach w $want { if {[string toupper [get_property INIT $idx([lindex $w 0])]] ne [string toupper [lindex $w 1]]} { incr bad } }
  puts "READBACK $tag cells=[llength $want] mismatches=$bad"
  set nlock 0; foreach w $want { if {[get_property LOCK_PINS $idx([lindex $w 0])] ne ""} { incr nlock } }
  puts "LOCK_PINS still set on $nlock / [llength $want] cells"
  dump_state ${pre}_after_$tag.txt
  report_timing_summary -file ${pre}_timing_$tag.rpt
  set t [clock milliseconds]; write_verilog -mode funcsim -force ${pre}_${tag}_funcsim.v; lap write_funcsim_$tag $t
}
