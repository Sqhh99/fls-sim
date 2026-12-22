function s = bf_l1(b, G, p)
%BF_L1  Sparse least squares with an L1 penalty, solved with FISTA.
%   Beck and Teboulle, SIAM J. Imaging Sci. 2, 2009.
%   b  (beams x rows) delay-and-sum beams, one column per range
%   G  (beams x beams) response of the array, from fls_response
%   p.l1_weight          penalty relative to the strongest beam of a row
%   p.l1_iterations
top = max(real(eig(G)));                               % step size 1/top
lambda = p.l1_weight * max(abs(b), [], 1) / top;
s = complex(zeros(size(b)));
z = s;  t = 1;
for k = 1:p.l1_iterations
    v = z - (G * z - b) / top;                         % gradient step
    new = v .* max(0, 1 - lambda ./ max(abs(v), 1e-300));       % soft threshold
    t_new = (1 + sqrt(1 + 4 * t^2)) / 2;
    z = new + (t - 1) / t_new * (new - s);
    s = new;  t = t_new;
end
end
