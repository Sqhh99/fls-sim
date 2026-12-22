function y = bf_wiener(x, w, p)
%BF_WIENER  Delay and sum with a scaled Wiener postfilter.
%   Nilsen and Holm, IEEE Trans. UFFC 57, 2010.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   w  (elements x 1) element weights that sum to 1
%   p.wiener_exponent    0: Wiener filter, 1: coherence factor
M = size(x, 2);
m = mean(x, 2);
signal = abs(m).^2;
noise = mean(abs(x - m).^2, 2) / M;
y = (x * w) .* fls_ratio(signal, signal + M^p.wiener_exponent * noise);
end
