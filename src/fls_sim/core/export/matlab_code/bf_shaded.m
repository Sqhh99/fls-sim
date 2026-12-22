function y = bf_shaded(x, w, ~)
%BF_SHADED  Delay and sum with Chebyshev, Taylor or other element weights.
%   The window itself is computed in fls_taper.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   w  (elements x 1) element weights that sum to 1
y = x * w;
end
