function s = bf_rl(b, G, p)
%BF_RL  Richardson-Lucy deconvolution of the beam power.
%   Richardson, J. Opt. Soc. Am. 62, 1972; Lucy, Astron. J. 79, 1974.
%   b  (beams x rows) delay-and-sum beams, one column per range
%   G  (beams x beams) response of the array, from fls_response
%   p.rl_iterations      too many amplify noise
H = abs(G).^2;                                         % point spread function of the power
column = sum(H, 1).';
K = H ./ column.';
power = abs(b).^2;
q = power;
for k = 1:p.rl_iterations
    q = q .* (K' * (power ./ max(K * q, 1e-300)));
end
s = sqrt(q ./ column);
end
