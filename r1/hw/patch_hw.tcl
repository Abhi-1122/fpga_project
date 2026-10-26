# env: IN=routed.dcp PATCH=patch_A.txt OUT=patched.bit [NOPATCH=1 to only re-write the unpatched design]
source $::env(HOME)/lutnn_r0/kan/common.tcl
set in $::env(IN); set pf $::env(PATCH); set out $::env(OUT)
set T0 [clock milliseconds]
set t [clock milliseconds]; open_checkpoint $in; lap open_checkpoint $t
set want {}
set f [open $pf]; foreach line [split [read $f] "\n"] { if {$line ne ""} { lappend want [split $line " "] } }; close $f
set t [clock milliseconds]
foreach c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *kan_axis_1/*}] { set idx([lindex [split [get_property NAME $c] /] end]) $c }
puts "PATCH_CELLS [llength $want] indexed_LUT6 [array size idx]"
lap index_cells $t
if {![info exists ::env(NOPATCH)]} {
  set t [clock milliseconds]
  foreach w $want { set_property INIT [lindex $w 1] $idx([lindex $w 0]) }
  lap set_INIT $t
  set bad 0
  foreach w $want { if {[string toupper [get_property INIT $idx([lindex $w 0])]] ne [string toupper [lindex $w 1]]} { incr bad } }
  puts "READBACK cells=[llength $want] mismatches=$bad"
}
route_summary
puts "WNS [wns]"
set t [clock milliseconds]
write_bitstream -force -cell level0_i/ulp $out
lap write_bitstream $t
lap patch_path_total $T0
