function y = bf_dsdmas(x, ~, ~)
%BF_DSDMAS  Double-stage delay multiply and sum.
%   Mozaffarzadeh et al., IEEE Trans. Biomed. Eng. 65, 2018.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
M = size(x, 2);
s = fls_root(x, 2);
if M < 3
    y = (sum(s, 2).^2 - sum(s.^2, 2)) / (M * (M - 1));
    return
end
after = cumsum(s, 2, 'reverse') - s;                   % sum over the later elements
t = fls_root(s(:, 1:M - 1) .* after(:, 1:M - 1), 2);   % first stage: M-1 partial sums
n = M - 1:-1:1;
y = (sum(t, 2).^2 - sum(t.^2, 2)) / (sum(sqrt(n))^2 - sum(n));
end
