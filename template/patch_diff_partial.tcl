# IN=routed.dcp REF=ref.bit PATCH=patch.txt PREFIX=x : patch INITs, write FULL bitstream and DIFFERENCE-BASED partial bitstream vs REF
source common.tcl
set in $::env(IN); set pf $::env(PATCH); set pre $::env(PREFIX); set ref $::env(REF)
set T0 [clock milliseconds]
open_checkpoint $in
set_property SEVERITY {Warning} [get_drc_checks {NSTD-1 UCIO-1}]
set want {}
set f [open $pf]; foreach line [split [read $f] "\n"] { if {$line ne ""} { lappend want [split $line " "] } }; close $f
foreach c [get_cells -hier -filter {REF_NAME == LUT6}] { set idx([lindex [split [get_property NAME $c] /] end]) $c }
foreach w $want { set_property INIT [lindex $w 1] $idx([lindex $w 0]) }
lap open_and_patch $T0
set t [clock milliseconds]
if {[catch {write_bitstream -force -reference_bitfile $ref -bin_file ${pre}_diff} err]} { puts "DIFFPR_FAILED: $err" } else { lap write_difference_bitstream $t }
