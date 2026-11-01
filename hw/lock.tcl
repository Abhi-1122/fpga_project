# opt_design pre-hook: pin-lock the template LUTs so a later INIT patch needs no re-route
set c [get_cells -hier -filter {REF_NAME == LUT6 && NAME =~ *kan_axis_1/*t_*_b*_l*}]
foreach x $c { set_property LOCK_PINS {I0:A1 I1:A2 I2:A3 I3:A4 I4:A5 I5:A6} $x }
puts "LOCKPINS_SET [llength $c]"
