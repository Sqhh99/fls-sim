function y = bf_lca(x, ~, p)
%BF_LCA  Low-complexity adaptive beamformer: the window with the least output.
%   Synnevaag, Austeng and Holm, IEEE Trans. UFFC 58, 2011.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.lca_steering       offset of the steered windows in beamwidths
M = size(x, 2);
n = (0:M - 1).' - (M - 1) / 2;
shifts = [0, -p.lca_steering, p.lca_steering];
if p.lca_steering == 0, shifts = 0; end
W = [];
for beta = [0 1.5 3 4.5 6]                             % Kaiser windows
    for shift = shifts
        v = besseli(0, beta * sqrt(1 - (2 * n / M).^2)) .* exp(2i * pi * shift * n / M);
        W(:, end + 1) = v / sum(v);                    %#ok<AGROW>
    end
end
Y = x * W;
[~, k] = min(abs(Y).^2, [], 2);
y = Y(sub2ind(size(Y), (1:size(Y, 1)).', k));
end
