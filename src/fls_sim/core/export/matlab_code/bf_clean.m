function s = bf_clean(b, G, p)
%BF_CLEAN  Coherent CLEAN.
%   Hoegbom, Astron. Astrophys. Suppl. 15, 1974.
%   b  (beams x rows) delay-and-sum beams, one column per range
%   G  (beams x beams) response of the array, from fls_response
%   p.clean_iterations   components per row
%   p.clean_gain         share of the peak removed in one step
%   p.clean_beam         width of the restored beam relative to the array beam
left = b;
found = complex(zeros(size(b)));
for k = 1:p.clean_iterations
    [~, beam] = max(abs(left).^2, [], 1);
    i = sub2ind(size(b), beam, 1:size(b, 2));
    a = p.clean_gain * left(i);
    found(i) = found(i) + a;
    left = left - G(:, beam) .* a;
end
if p.clean_beam > 0                                    % restore with a Gaussian beam
    u = p.sin_bearing(:);
    width = 1.2 * p.sine_cell * p.clean_beam;
    found = exp(-4 * log(2) * ((u - u.') / width).^2) * found;
end
s = found + left;
end
