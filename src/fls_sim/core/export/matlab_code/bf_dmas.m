function y = bf_dmas(x, ~, ~)
%BF_DMAS  Delay multiply and sum over all pairs of elements.
%   Matrone et al., IEEE Trans. Med. Imaging 34, 2015.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
M = size(x, 2);
s = fls_root(x, 2);                                    % signed square roots
y = (sum(s, 2).^2 - sum(s.^2, 2)) / (M * (M - 1));     % all pairs in O(M)
end
