function y = bf_nsi(x, ~, p)
%BF_NSI  Null subtraction imaging.
%   Agarwal et al., IEEE Trans. UFFC 66, 2019.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.nsi_offset         smaller is sharper
M = size(x, 2);
c = p.nsi_offset;
half = sign((0:M - 1).' - (M - 1) / 2);
zero = x * half / M;                                   % beam with a null in the look direction
flat = c * mean(x, 2);
y = ((abs(zero + flat) + abs(flat - zero)) / 2 - abs(zero)) / c;
end
