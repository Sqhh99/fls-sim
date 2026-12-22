function y = bf_pcf(x, w, p)
%BF_PCF  Delay and sum times the phase coherence factor.
%   Camacho, Parrilla and Fritsch, IEEE Trans. UFFC 56, 2009.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   w  (elements x 1) element weights that sum to 1
%   p.pcf_sensitivity    0 leaves the plain sum
phi = angle(x);
other = phi + pi;                                      % second reading avoids false scatter at +-pi
other(phi > 0) = phi(phi > 0) - pi;
spread = min(std(phi, 1, 2), std(other, 1, 2)) / (pi / sqrt(3));
pcf = max(0, 1 - p.pcf_sensitivity * spread);
y = (x * w) .* pcf;
end
