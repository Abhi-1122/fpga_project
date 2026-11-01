# copy of r1/hw/pack.tcl; the L RTL is Verilog (*.v), not VHDL.  env: SRC (dir with top.v neurons.v), XO (output), WRAP (kan_axis.v)
set tag [file rootname [file tail $::env(XO)]]
create_project kp_$tag ./kp_$tag -part xcu50-fsvh2104-2-e -force
add_files [concat [glob $::env(SRC)/*.v] $::env(WRAP)]
set_property top kan_axis [current_fileset]
update_compile_order -fileset sources_1
ipx::package_project -root_dir ./ip_$tag -vendor iiit.ac.in -library kernel -taxonomy /KernelIP -import_files -set_current true
set c [ipx::current_core]
foreach b {s_axis m_axis} { ipx::associate_bus_interfaces -busif $b -clock ap_clk $c }
set_property sdx_kernel true $c
set_property sdx_kernel_type rtl $c
ipx::update_checksums $c
ipx::save_core $c
puts "BUSIFS [llength [ipx::get_bus_interfaces -of $c]]"
package_xo -force -xo_path $::env(XO) -kernel_name kan_axis -ip_directory ./ip_$tag -ctrl_protocol ap_ctrl_none
