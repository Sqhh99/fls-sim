function y = bf_das(x, w, ~)
%BF_DAS  Focused delay and sum.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   w  (elements x 1) element weights that sum to 1
y = x * w;
end
