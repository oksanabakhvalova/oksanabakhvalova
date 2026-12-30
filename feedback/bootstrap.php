<?php
declare(strict_types=1);
// Draft: no configuration or credentials in the public directory or repository.
ini_set('display_errors', '0');
header('Cache-Control: no-store, private');
header('X-Content-Type-Options: nosniff');
header('X-Robots-Tag: noindex, nofollow');
header('Referrer-Policy: same-origin');
header('X-Frame-Options: DENY');
const OKB_ORIGIN = 'https://oksanabakhvalova.ru';
final class FeedbackError extends RuntimeException { public function __construct(public readonly int $http, string $message) { parent::__construct($message); } }
function cfg(): array {
    static $config;
    if (isset($config)) return $config;
    $root = realpath(dirname(__DIR__));
    $path = realpath(getenv('OKB_FEEDBACK_CONFIG') ?: dirname((string)$root,2).'/.okb-feedback/config.php');
    if (!$root || !$path || str_starts_with($path, $root.DIRECTORY_SEPARATOR) || !is_readable($path)) throw new FeedbackError(503,'Обсуждения временно недоступны.');
    $c = require $path;
    if (!is_array($c) || ($c['enabled'] ?? false) !== true || !is_string($c['pepper'] ?? null) || strlen($c['pepper']) < 32 || !is_string($c['consent_version'] ?? null) || $c['consent_version']==='') throw new FeedbackError(503,'Обсуждения временно недоступны.');
    return $config=$c;
}
function db(): PDO {
    static $pdo;
    if (isset($pdo)) return $pdo;
    $c=cfg();
    return $pdo=new PDO($c['dsn'],$c['db_user'],$c['db_password'],[PDO::ATTR_ERRMODE=>PDO::ERRMODE_EXCEPTION,PDO::ATTR_EMULATE_PREPARES=>false,PDO::ATTR_DEFAULT_FETCH_MODE=>PDO::FETCH_ASSOC]);
}
function start_session(): void {
    if (session_status() === PHP_SESSION_ACTIVE) return;
    ini_set('session.use_strict_mode','1');ini_set('session.use_only_cookies','1');
    session_name('okb_feedback_session');
    session_set_cookie_params(['lifetime'=>0,'path'=>'/feedback/','secure'=>true,'httponly'=>true,'samesite'=>'Strict']);
    session_start();
    $_SESSION['csrf'] ??= bin2hex(random_bytes(32));
}
function csrf_check(mixed $token): void {
    if (($_SERVER['HTTP_ORIGIN'] ?? '')!==OKB_ORIGIN || !is_string($token) || !hash_equals((string)($_SESSION['csrf']??''),$token)) throw new FeedbackError(403,'Обновите страницу и повторите действие.');
}
function query(string $sql,array $args=[]): PDOStatement { $s=db()->prepare($sql);$s->execute($args);return $s; }
function rate(string $action,int $max,int $seconds): void {
    $ip=(string)($_SERVER['REMOTE_ADDR']??'unknown'); // never trust user-supplied forwarding headers
    $window=intdiv(time(),$seconds)*$seconds;
    $bucket=hash_hmac('sha256',$action.'|'.$window.'|'.$ip,cfg()['pepper']);
    query('INSERT INTO okb_feedback_limits (bucket,window_start,hits) VALUES (?,?,1) ON DUPLICATE KEY UPDATE hits=hits+1',[$bucket,$window]);
    $hits=(int)query('SELECT hits FROM okb_feedback_limits WHERE bucket=? AND window_start=?',[$bucket,$window])->fetchColumn();
    if ($hits>$max) throw new FeedbackError(429,'Слишком много запросов. Попробуйте позже.');
    if (random_int(1,100)===1) query('DELETE FROM okb_feedback_limits WHERE window_start < ? LIMIT 1000',[time()-172800]);
}
function article_slug(mixed $value): string {
    if (!is_string($value)||!preg_match('/\A[a-z0-9][a-z0-9-]{0,99}\z/D',$value)) throw new FeedbackError(404,'Статья не найдена.');
    $path=dirname(__DIR__).'/blog/'.$value.'/index.html';
    $html=is_file($path)?file_get_contents($path,false,null,0,500000):false;
    if (!is_string($html)||!str_contains($html,'"@type":"Article"')||!str_contains($html,OKB_ORIGIN.'/blog/'.$value.'/')) throw new FeedbackError(404,'Статья не найдена.');
    return $value;
}
function visitor(bool $create=false): ?string {
    $raw=$_COOKIE['okb_feedback_visitor']??'';
    if (!is_string($raw)||!preg_match('/\A[a-f0-9]{64}\z/D',$raw)) {
        if (!$create) return null;
        $raw=bin2hex(random_bytes(32));
        setcookie('okb_feedback_visitor',$raw,['expires'=>time()+31536000,'path'=>'/feedback/','secure'=>true,'httponly'=>true,'samesite'=>'Strict']);
    }
    return hash_hmac('sha256',$raw,cfg()['pepper']);
}
function valid_text(mixed $x,int $min,int $max): string {
    if (!is_string($x)||!mb_check_encoding($x,'UTF-8')) throw new FeedbackError(422,'Проверьте заполнение полей.');
    $x=trim(str_replace(["\r\n","\r"],"\n",$x));
    if (mb_strlen($x,'UTF-8')<$min||mb_strlen($x,'UTF-8')>$max||preg_match('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/',$x)) throw new FeedbackError(422,'Проверьте длину и содержание полей.');
    return $x;
}
function esc(mixed $x): string {return htmlspecialchars((string)$x,ENT_QUOTES|ENT_SUBSTITUTE,'UTF-8');}
function state(string $article,?string $who): array {
    $count=(int)query('SELECT COUNT(*) FROM okb_reactions WHERE article=?',[$article])->fetchColumn();
    $liked=$who!==null&&(bool)query('SELECT 1 FROM okb_reactions WHERE article=? AND visitor=?',[$article,$who])->fetchColumn();
    $comments=query("SELECT display_name,body,created_at,author_reply FROM okb_comments WHERE article=? AND status='approved' ORDER BY id DESC LIMIT 100",[$article])->fetchAll();
    return ['likes'=>$count,'liked'=>$liked,'comments'=>$comments,'csrf'=>$_SESSION['csrf']];
}
