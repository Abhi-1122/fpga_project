# IN=routed.dcp PATCH=patch.txt PREFIX=x   -> patch INITs on routed design and write bitstream
source common.tcl
set_msg_config -id {Vivado 12-4739} -suppress
set in $::env(IN); set pf $::env(PATCH); set pre $::env(PREFIX)
set T0 [clock milliseconds]
set t [clock milliseconds]; open_checkpoint $in; lap open_checkpoint $t
set_property SEVERITY {Warning} [get_drc_checks {NSTD-1 UCIO-1}]
set want {}
set f [open $pf]; foreach line [split [read $f] "\n"] { if {$line ne ""} { lappend want [split $line " "] } }; close $f
set t [clock milliseconds]
foreach c [get_cells -hier -filter {REF_NAME == LUT6}] { set idx([lindex [split [get_property NAME $c] /] end]) $c }
foreach w $want { set_property INIT [lindex $w 1] $idx([lindex $w 0]) }
lap index_and_set_INIT $t
set t [clock milliseconds]; write_bitstream -force -bin_file ${pre}; lap write_bitstream $t
lap patch_path_total $T0
