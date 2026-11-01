library ieee; use ieee.std_logic_1164.all; use ieee.numeric_std.all; use work.PkgKAN.all;
entity top is port (clk : in std_logic;
  din_flat : in std_logic_vector(127 downto 0); dout_flat : out std_logic_vector(29 downto 0)); end entity;
architecture rtl of top is signal inp : input_vec_t; signal outp : output_vec_t; begin
  gi : for i in 0 to 15 generate inp(i) <= unsigned(din_flat(i*8+7 downto i*8)); end generate;
  go : for i in 0 to 4 generate dout_flat(i*6+5 downto i*6) <= std_logic_vector(outp(i)); end generate;
  kan_inst : entity work.KAN port map (clk => clk, en => '1', input => inp, output => outp);
end architecture;
